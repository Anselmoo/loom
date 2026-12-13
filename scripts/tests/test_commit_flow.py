"""POC — not production code, may be deleted.

The commit guard and the CI gate agree: close -> commit -> seal -> commit evidence passes
`loom.py check` unchanged; a commit of anything close did not see is blocked.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import bash, git, loom


def build(repo: Path, name: str = "feature.txt", text: str = "done\n") -> None:
    (repo / "src" / name).write_text(text)


def test_commit_of_watched_files_needs_a_claim(repo: Path) -> None:
    build(repo)
    git(repo, "add", "-A")
    result = bash(repo, 'git commit -m "feat: x"')
    assert result.code == 2 and "no bead is claimed" in result.stderr


def test_commit_blocked_while_record_open(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    build(repo)
    git(repo, "add", "src")
    assert bash(repo, 'git commit -m "feat: x"').code == 2


def test_full_flow_close_commit_seal_commit_passes_check(repo: Path) -> None:
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    build(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "src")
    assert bash(repo, 'git commit -m "feat: read header"').code == 0
    git(repo, "commit", "-qm", "feat: read header")
    assert loom.main(["seal", "tl-b1n.1"]) == 0
    git(repo, "add", "loom")
    assert bash(repo, 'git commit -m "docs: evidence"').code == 0  # loom root is not watched
    git(repo, "commit", "-qm", "docs: evidence")
    assert loom.main(["check", "--base", "main"]) == 0


def test_commit_blocked_when_content_changed_after_close(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    build(repo)
    loom.main(["close", "tl-b1n.1"])
    build(repo, text="changed after close\n")
    git(repo, "add", "src")
    result = bash(repo, 'git commit -m "feat: x"')
    assert result.code == 2 and "differs" in result.stderr
    assert loom.main(["seal", "tl-b1n.1"]) == 1


def test_commit_all_flag_counts_unstaged_tracked_files(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    build(repo)
    loom.main(["close", "tl-b1n.1"])
    git(repo, "add", "src")
    (repo / "src" / "base.txt").write_text("tracked edit nobody closed\n")
    assert bash(repo, 'git commit -m "feat: x"').code == 0
    assert bash(repo, 'git commit -am "feat: x"').code == 2


def test_non_commit_git_commands_pass(repo: Path) -> None:
    assert bash(repo, "git status && git log --oneline").code == 0
    assert bash(repo, "echo commit").code == 0


def test_merge_train_commit_is_covered_by_its_beads(repo: Path) -> None:
    loom.main(["claim", "tl-two", "--no-bd"])
    build(repo, "two.txt")
    assert loom.main(["close", "tl-two"]) == 0
    loom.main(["release", "tl-two"])
    assert loom.main(["claim", "tl-b1n.1", "--no-bd", "--beads", "tl-two"]) == 0
    build(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "src")
    assert bash(repo, 'git commit -m "chore: integrate"').code == 0
    (repo / "src" / "stray.txt").write_text("no bead saw this\n")
    git(repo, "add", "src")
    assert bash(repo, 'git commit -m "chore: integrate"').code == 2


def test_external_ci_result_closes_a_record(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    build(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: x")
    sha = git(repo, "rev-parse", "HEAD").strip()
    assert loom.main(["close", "tl-b1n.1", "--ci", "https://ci.example/jobs/42", "--sha", sha, "--exit", "0"]) == 0
    git(repo, "add", "loom")
    git(repo, "commit", "-qm", "docs: evidence")
    assert loom.main(["check", "--base", "main"]) == 0


def test_amended_criterion_is_rerun_at_close(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    assert loom.main(["amend", "tl-b1n.1", "--run", "test -f src/extra.txt", "--why", "reviewer"]) == 0
    build(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 1  # the reviewer's criterion still fails
    (repo / "src" / "extra.txt").write_text("x\n")
    assert loom.main(["close", "tl-b1n.1"]) == 0


# ---------------------------------------------------------------- commits that stage in the same command


@pytest.mark.parametrize(
    "command",
    [
        "git add -A && git commit -m x",
        "git commit -m x src/feature.txt",
        "git -C . commit -am x",
        'git -c user.name=x commit -m "x" -- src/feature.txt',
        "git add src; git commit -m x",
    ],
)
def test_staging_in_the_same_command_cannot_bypass_the_guard(repo: Path, command: str) -> None:
    build(repo)  # watched change, nothing staged, no claim
    result = bash(repo, command)
    assert result.code == 2, command


def test_add_and_commit_in_one_command_passes_after_close(repo: Path) -> None:
    loom.main(["claim", "tl-b1n.1", "--no-bd"])
    build(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 0
    assert bash(repo, 'git add src && git commit -m "feat: read header"').code == 0
    (repo / "src" / "stray.txt").write_text("not proven\n")
    assert bash(repo, 'git add src && git commit -m "feat: read header"').code == 2


def test_bead_export_refreshed_on_close(repo: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch) -> None:
    """close runs `bd export -o <root>/work/beads.jsonl` when bd is on PATH."""
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    bin_dir = tmp_path_factory.mktemp("fakebd")
    fake = bin_dir / "bd"
    fake.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = export ] && [ "$2" = -o ]; then echo \'{"id": "exported"}\' > "$3"; exit 0; fi\n'
        "exit 1\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    assert (repo / "loom" / "work" / "beads.jsonl").read_text() == '{"id": "exported"}\n'
