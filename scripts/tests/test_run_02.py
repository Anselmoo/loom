"""parallel beads in worktrees.

The file store keeps one line per bead id and resolves duplicates from a merge the same way in
every reader; trace names such duplicates; ids made in a linked worktree carry the main repo's
prefix; the commit guard judges the repo a commit runs in; and a file the branch added and
removed again can be committed after close.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

import pytest
from conftest import bash, git, loom

from loomlib.beads import all_beads, read_bead

STORE = Path("loom") / "work" / "store.jsonl"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str]:
    """Run loom.main and return its exit code with stdout and stderr joined."""
    capsys.readouterr()
    try:
        code = loom.main(list(argv))
    except SystemExit as stop:
        code = int(stop.code or 0)
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def write_store(repo: Path, lines: list[dict]) -> None:
    """Switch the repo to the file tracker and write the store lines as given, duplicates kept."""
    (repo / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')
    (repo / STORE).write_text("".join(json.dumps(line) + "\n" for line in lines))


def store_ids(repo: Path) -> list[str]:
    """The id of every store line, in file order."""
    return [json.loads(x)["id"] for x in (repo / STORE).read_text().splitlines() if x.strip()]


# ---------------------------------------------------------------- one line per bead id


@pytest.mark.parametrize(
    ("first", "second", "winner"),
    [
        ("closed", "open", "first"),
        ("open", "closed", "second"),
        ("in_progress", "open", "first"),
        ("open", "in_progress", "second"),
        ("blocked", "open", "first"),
        ("closed", "in_progress", "first"),
        ("in_progress", "closed", "second"),
        ("closed", "blocked", "first"),
        ("in_progress", "blocked", "second"),
        ("blocked", "in_progress", "second"),
        ("open", "blocked", "second"),
        ("blocked", "closed", "second"),
        ("open", "open", "second"),
        ("closed", "closed", "second"),
        ("in_progress", "in_progress", "second"),
        ("blocked", "blocked", "second"),
    ],
)
def test_duplicate_store_lines_resolve_the_same_everywhere(
    repo: Path, capsys: pytest.CaptureFixture[str], first: str, second: str, winner: str
) -> None:
    """Most advanced status wins (closed > in_progress/blocked > open), ties by the later line.

    All 16 ordered pairs of the four statuses. read_bead, all_beads and `bead show` all name the same line.
    """
    write_store(
        repo,
        [
            {"id": "loom-7", "title": "first", "status": first},
            {"id": "loom-8", "title": "other", "status": "open"},
            {"id": "loom-7", "title": "second", "status": second},
        ],
    )
    root = repo / "loom"
    expected = {"first": (first, "first"), "second": (second, "second")}[winner]
    one = read_bead(repo, "loom-7", root)
    listed = [b for b in all_beads(repo, root) if b["id"] == "loom-7"]
    assert (one["status"], one["title"]) == expected
    assert len(listed) == 1 and (listed[0]["status"], listed[0]["title"]) == expected
    code, out = run(capsys, "bead", "show", "loom-7")
    assert code == 0
    assert out.splitlines()[0].startswith(f"loom-7 {expected[0]} ") and f"title: {expected[1]}" in out


def test_trace_reports_a_duplicate_bead_id(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Two store lines for one id are a loose end; one line per id is not."""
    write_store(
        repo,
        [
            {"id": "loom-7", "title": "a", "status": "open"},
            {"id": "loom-8", "title": "b", "status": "open"},
            {"id": "loom-7", "title": "a", "status": "closed"},
        ],
    )
    code, out = run(capsys, "trace")
    assert code == 0
    assert "duplicate-bead-id: loom-7" in out
    assert "duplicate-bead-id: loom-8" not in out


def test_any_store_write_keeps_one_line_per_id(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A write after a merge keeps the winning line only, and trace stops reporting the id."""
    write_store(
        repo,
        [
            {"id": "loom-7", "title": "done", "status": "closed"},
            {"id": "loom-8", "title": "b", "status": "open"},
            {"id": "loom-7", "title": "stale", "status": "open"},
        ],
    )
    assert run(capsys, "bead", "note", "loom-8", "a note")[0] == 0
    assert sorted(store_ids(repo)) == ["loom-7", "loom-8"]
    kept = [json.loads(x) for x in (repo / STORE).read_text().splitlines() if '"loom-7"' in x]
    assert kept[0]["status"] == "closed" and kept[0]["title"] == "done"
    assert "duplicate-bead-id" not in run(capsys, "trace")[1]


# ---------------------------------------------------------------- ids in a linked worktree


def test_bead_new_in_a_linked_worktree_uses_the_main_repo_prefix(
    repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A worktree folder named agent-abc gives ids with the main repo's prefix, not agentabc."""
    worktree = tmp_path_factory.mktemp("trees") / "agent-abc"
    git(repo, "worktree", "add", "-q", "-b", "bead/x", str(worktree))
    (worktree / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')
    monkeypatch.chdir(worktree)
    code, out = run(capsys, "bead", "new", "--paths", "src/", "--title", "In a worktree")
    prefix = re.sub(r"[^a-z0-9]", "", repo.name.lower())[:8]
    assert code == 0
    assert out.strip() == f"{prefix}-1"
    assert not out.strip().startswith("agentabc")


def test_bead_new_in_the_main_checkout_keeps_its_prefix(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Outside a linked worktree the prefix is the repo folder's name, as before."""
    (repo / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')
    code, out = run(capsys, "bead", "new", "--paths", "src/", "--title", "Main")
    assert code == 0 and out.strip() == re.sub(r"[^a-z0-9]", "", repo.name.lower())[:8] + "-1"


# ---------------------------------------------------------------- the commit is judged by its own repo


@pytest.fixture
def other(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A second repo that opted in to loom (an empty .loom.toml), with no claim, watching src/ by default."""
    path = tmp_path_factory.mktemp("other")
    (path / ".loom.toml").write_text("[tool.loom]\n")
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.org")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    (path / "src").mkdir()
    (path / "src" / "base.txt").write_text("x\n")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "chore: init")
    return path


def stage_unclaimed(path: Path) -> None:
    """Stage a watched file in a repo that has no claim."""
    (path / "src" / "new.txt").write_text("unclaimed\n")
    git(path, "add", "src")


@pytest.mark.parametrize(
    "template",
    [
        "git -C {abs} commit -m x",
        "git -C {rel} commit -m x",
        "cd {abs} && git commit -m x",
        "cd {rel} && git commit -m x",
    ],
)
def test_commit_in_another_repo_is_judged_by_that_repo(repo: Path, other: Path, template: str) -> None:
    """The session repo is clean; the other repo commits an unclaimed watched file: blocked."""
    stage_unclaimed(other)
    command = template.format(abs=shlex.quote(str(other)), rel=shlex.quote(os.path.relpath(other, repo)))
    result = bash(repo, command)
    assert result.code == 2 and "no bead is claimed" in result.stderr


@pytest.mark.parametrize("template", ["git -C {abs} commit -m x", "cd {abs} && git commit -m x"])
def test_staged_files_of_the_session_repo_do_not_block_another_repo(repo: Path, other: Path, template: str) -> None:
    """The session repo has an unclaimed staged file; a commit in the clean other repo passes."""
    stage_unclaimed(repo)
    assert bash(repo, template.format(abs=shlex.quote(str(other)))).code == 0


@pytest.mark.parametrize("command", ["git commit -m x", "git commit -C HEAD", "git -c user.name=x commit -m x"])
def test_plain_commit_keeps_judging_the_session_repo(repo: Path, command: str) -> None:
    """Without git's own -C or a cd the session cwd's repo is judged, as before.

    `commit -C <commit>` reuses a message; it names no repo.
    """
    stage_unclaimed(repo)
    result = bash(repo, command)
    assert result.code == 2 and "no bead is claimed" in result.stderr


# ---------------------------------------------------------------- add, then remove


def close_with_scratch(repo: Path) -> None:
    """Claim tl-b1n.1, commit the feature with a scratch file, delete the scratch, close."""
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "src" / "scratch.txt").write_text("temporary\n")
    git(repo, "add", "src")
    git(repo, "commit", "-qm", "feat: feature with scratch")
    (repo / "src" / "scratch.txt").unlink()
    assert loom.main(["close", "tl-b1n.1"]) == 0


@pytest.mark.parametrize("command", ['git commit -m "chore: drop scratch"', 'git commit -am "chore: drop scratch"'])
def test_deleting_a_file_added_after_the_claim_can_be_committed(repo: Path, command: str) -> None:
    """The scratch file is absent at the claim's base, so its staged deletion matches the close."""
    close_with_scratch(repo)
    git(repo, "rm", "-q", "--cached", "src/scratch.txt")
    assert bash(repo, command).code == 0


def test_deleting_a_file_that_existed_at_the_base_still_needs_a_close(repo: Path) -> None:
    """A deletion close never saw of a file present at the base stays blocked."""
    close_with_scratch(repo)
    git(repo, "rm", "-q", "--cached", "src/scratch.txt")
    git(repo, "rm", "-q", "src/base.txt")
    result = bash(repo, 'git commit -m "chore: drop"')
    assert result.code == 2 and "src/base.txt" in result.stderr


def test_deleting_a_file_close_saw_still_needs_a_new_close(repo: Path) -> None:
    """A file added after the claim that close saw with content, deleted later: close again."""
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "src" / "scratch.txt").write_text("temporary\n")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "src")
    git(repo, "commit", "-qm", "feat: feature with scratch")
    git(repo, "rm", "-q", "src/scratch.txt")
    result = bash(repo, 'git commit -m "chore: drop scratch"')
    assert result.code == 2 and "src/scratch.txt" in result.stderr


# ---------------------------------------------------------------- every repo a command commits to


@pytest.fixture
def third(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A third clean repo with no claim, watching src/ by default."""
    path = tmp_path_factory.mktemp("third")
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.org")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    (path / "src").mkdir()
    (path / "src" / "base.txt").write_text("x\n")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "chore: init")
    return path


def test_a_later_plain_commit_still_judges_the_session_repo(repo: Path, other: Path) -> None:
    """A clean other repo first, then a plain commit of unclaimed staged files: blocked."""
    stage_unclaimed(repo)
    result = bash(repo, f"git -C {shlex.quote(str(other))} commit -m x; git commit -m y")
    assert result.code == 2 and "no bead is claimed" in result.stderr


def test_an_earlier_plain_commit_still_judges_the_session_repo(repo: Path, other: Path) -> None:
    """A plain commit of unclaimed staged files, then a clean other repo: blocked."""
    stage_unclaimed(repo)
    result = bash(repo, f"git commit -m y; git -C {shlex.quote(str(other))} commit -m x")
    assert result.code == 2 and "no bead is claimed" in result.stderr


def test_commits_into_two_clean_repos_pass(repo: Path, other: Path, third: Path) -> None:
    """The session repo has unclaimed staged files, but the command commits only to two clean repos."""
    stage_unclaimed(repo)
    command = f"git -C {shlex.quote(str(other))} commit -m x && cd {shlex.quote(str(third))} && git commit -m y"
    assert bash(repo, command).code == 0
