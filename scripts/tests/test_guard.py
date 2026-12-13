"""POC — not production code, may be deleted.

Acceptance criteria 3 and 4: the hooks block what breaks the chain, and nothing else.
Each test feeds hook JSON to `loom.py guard <event>` in a subprocess.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FAILING_TEST, SCRIPT, bash, edit, git, hook, loom, stop


def claim(*extra: str) -> int:
    return loom.main(["claim", "tl-b1n.1", "--no-bd", *extra])


# ---------------------------------------------------------------- criterion 3: edits


def test_edit_under_watch_is_blocked_without_a_claim(repo: Path) -> None:
    result = edit(repo, "src/x.py")
    assert result.code == 2
    assert "/loom:loom-claim" in result.stderr


def test_edit_is_allowed_after_claim(repo: Path) -> None:
    assert edit(repo, "src/x.py").code == 2
    assert claim() == 0
    assert edit(repo, "src/x.py").code == 0


def test_docs_are_never_blocked(repo: Path) -> None:
    assert edit(repo, "docs/x.md").code == 0
    assert edit(repo, "docs/x.md", tool="Write").code == 0
    claim()
    assert edit(repo, "docs/x.md").code == 0


def test_the_loom_root_is_never_blocked_even_when_watched(repo: Path) -> None:
    assert edit(repo, "loom/requirements/io.md", watch="loom/,src/").code == 0


def test_notebook_and_write_tools_are_guarded(repo: Path) -> None:
    assert edit(repo, "src/n.ipynb", tool="NotebookEdit").code == 2
    assert edit(repo, "src/new.py", tool="Write").code == 2
    assert edit(repo, "src/m.py", tool="MultiEdit").code == 2


def test_paths_outside_the_repo_are_not_ours(repo: Path, tmp_path: Path) -> None:
    result = hook(repo, "pre-tool-use", {"tool_name": "Edit", "tool_input": {"file_path": "/etc/hosts"}})
    assert result.code == 0


def test_claim_without_acceptance_command_is_refused(repo: Path) -> None:
    assert loom.main(["claim", "tl-doc", "--no-bd"]) == 1
    assert edit(repo, "src/x.py").code == 2


def test_claim_opens_the_record_from_the_bead_acceptance(repo: Path) -> None:
    assert claim() == 0
    record = (repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").read_text()
    assert FAILING_TEST in record


def test_parked_bead_blocks_edits_until_reclaimed(repo: Path) -> None:
    claim()
    assert loom.main(["park", "tl-b1n.1", "--reason", "waiting on CI"]) == 0
    assert edit(repo, "src/x.py").code == 2
    assert claim() == 0
    assert edit(repo, "src/x.py").code == 0


def test_spike_allows_edits_but_not_commits(repo: Path) -> None:
    assert loom.main(["claim", "tl-doc", "--no-bd", "--spike"]) == 0
    assert edit(repo, "src/probe.py").code == 0
    (repo / "src" / "probe.py").write_text("probe\n")
    git(repo, "add", "-A")
    assert bash(repo, 'git commit -m "probe"').code == 2


def test_warn_mode_never_blocks_but_says_why(repo: Path) -> None:
    result = edit(repo, "src/x.py", enforce="warn")
    assert result.code == 0
    assert "/loom:loom-claim" in json.loads(result.stdout)["systemMessage"]


def test_off_mode_is_silent(repo: Path) -> None:
    result = edit(repo, "src/x.py", enforce="off")
    assert (result.code, result.stdout, result.stderr) == (0, "", "")


def test_claim_is_per_branch(repo: Path) -> None:
    claim()
    assert edit(repo, "src/x.py").code == 0
    git(repo, "checkout", "-qb", "slice/other")
    assert edit(repo, "src/x.py").code == 2


# ---------------------------------------------------------------- criterion 4: stop


def test_stop_with_open_record_blocks_once_then_passes(repo: Path) -> None:
    claim()
    first = stop(repo, active=False)
    assert first.code == 2
    assert "close or park" in first.stderr.lower()
    assert stop(repo, active=True).code == 0


def test_stop_hook_active_passes_even_when_the_diff_changed(repo: Path) -> None:
    claim()
    assert stop(repo, active=False).code == 2
    (repo / "src" / "feature.txt").write_text("work in progress\n")
    assert stop(repo, active=True).code == 0


def test_stop_reminds_again_only_after_new_work(repo: Path) -> None:
    claim()
    assert stop(repo, active=False).code == 2
    assert stop(repo, active=False).code == 0  # nothing new: a long CI wait stops quietly
    (repo / "src" / "feature.txt").write_text("more work\n")
    assert stop(repo, active=False).code == 2


def test_stop_passes_without_claim_or_after_close(repo: Path) -> None:
    assert stop(repo, active=False).code == 0
    claim()
    (repo / "src" / "feature.txt").write_text("done\n")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    assert stop(repo, active=False).code == 0


# ---------------------------------------------------------------- python too old


@pytest.mark.parametrize(
    "argv, enforce, code, stream, text",
    [
        (["loom.py", "guard", "pre-tool-use"], "block", 2, "err", "NOT enforcing"),  # block fails closed
        (["loom.py", "guard", "pre-tool-use"], "warn", 0, "out", "NOT enforcing"),
        (["loom.py", "guard", "stop"], "", 0, "out", "NOT enforcing"),
        (["loom.py", "guard", "session-start"], "block", 0, "out", "Python 3.12+"),  # context, never blocks
        (["loom.py", "status"], "block", 1, "err", "Python 3.12+"),
    ],
)
def test_too_old_python_is_never_silent(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    enforce: str,
    code: int,
    stream: str,
    text: str,
) -> None:
    """What loom.py does under a Python without tomllib, tested without needing one."""
    monkeypatch.setattr("sys.argv", argv)
    monkeypatch.setenv("CLAUDE_PLUGIN_OPTION_ENFORCE", enforce)
    with pytest.raises(SystemExit) as exit_info:
        loom._too_old()
    assert exit_info.value.code == code
    captured = capsys.readouterr()
    assert text in (captured.err if stream == "err" else captured.out)


@pytest.mark.parametrize("version, code", [((3, 11, 9, "final", 0), 1), ((3, 12, 0, "final", 0), 0)])
def test_python_floor_is_3_12(version: tuple, code: int) -> None:
    """the entry point refuses Python 3.11 and names 3.12; 3.12 runs."""
    probe = (
        "import runpy, sys\n"
        f"sys.version_info = {version!r}\n"
        "sys.argv = ['loom.py', '--help']\n"
        f"runpy.run_path({str(SCRIPT)!r}, run_name='__main__')\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_OPTION_ENFORCE"}
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == code, result.stderr
    if code:
        assert "loom needs Python 3.12+" in result.stderr


# ---------------------------------------------------------------- user prompt and session start


def test_user_prompt_names_the_claimed_bead(repo: Path) -> None:
    assert hook(repo, "user-prompt-submit", {"prompt": "go on"}).stdout == ""
    claim()
    out = json.loads(hook(repo, "user-prompt-submit", {"prompt": "go on"}).stdout)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "tl-b1n.1" in context and FAILING_TEST in context


def test_session_start_never_blocks_and_names_the_claim(repo: Path) -> None:
    claim()
    result = hook(repo, "session-start", {"source": "startup"})
    assert result.code == 0
    assert "claimed on slice/tl-b1n.1: tl-b1n.1" in result.stdout


def test_session_start_warns_when_watch_matches_nothing(repo: Path) -> None:
    result = hook(repo, "session-start", {"source": "startup"}, watch="crates/")
    assert result.code == 0
    assert "matches no tracked file" in result.stdout


def test_spike_then_claim_opens_the_record_for_a_test_under_watch(repo: Path) -> None:
    assert loom.main(["claim", "tl-two", "--no-bd", "--spike"]) == 0
    assert edit(repo, "src/test_two.py", tool="Write").code == 0  # the failing test under watch
    assert loom.main(["claim", "tl-two", "--no-bd"]) == 0  # now a bead with a record
    assert (repo / "loom" / "evidence" / "tl-two" / "record.toml").is_file()
    assert edit(repo, "src/two.py").code == 0


# ---------------------------------------------------------------- unexpected errors


def test_broken_config_blocks_in_block_mode_and_warns_otherwise(repo: Path) -> None:
    (repo / "pyproject.toml").write_text("[tool.loom\nbroken = \n")
    blocked = edit(repo, "src/x.py")
    assert blocked.code == 2 and "guard error" in blocked.stderr
    warned = edit(repo, "src/x.py", enforce="warn")
    assert warned.code == 0 and "guard error" in warned.stdout
    assert hook(repo, "session-start", {"source": "startup"}).code == 0


# ---------------------------------------------------------------- forged claim files


def test_forged_claim_file_unlocks_nothing(repo: Path) -> None:
    """A claim file that `loom.py claim` did not write (no matching seal in the git dir) is ignored."""
    from loomlib.claims import claim_path

    claim()  # a real claim opens the evidence record, so only the claim file is missing below
    assert loom.main(["release", "tl-b1n.1"]) == 0
    forged = claim_path(repo / "loom", "slice/tl-b1n.1")
    forged.parent.mkdir(parents=True, exist_ok=True)
    forged.write_text('bead = "tl-b1n.1"\nmode = "bead"\nacceptance = "true"\nbeads = ["tl-b1n.1"]\n')
    result = edit(repo, "src/feature.py")
    assert result.code == 2 and "no bead is claimed" in result.stderr
    claim()
    assert edit(repo, "src/feature.py").code == 0  # the real claim unlocks
    forged.write_text(forged.read_text().replace('mode = "bead"', 'mode = "spike"'))
    assert edit(repo, "src/feature.py").code == 2  # an edited claim file loses its seal


def test_forged_claim_file_cannot_be_written_with_edit_or_write(repo: Path) -> None:
    targets = (
        "loom/.state/claims/slice__tl-b1n.1.toml",
        "loom/.STATE/claims/slice__tl-b1n.1.toml",  # same folder on a case-insensitive disk
        ".git/loom/claims/slice__tl-b1n.1.sha256",  # the seal
        ".GIT/Loom/claims/slice__tl-b1n.1.sha256",
    )
    for target in targets:
        for tool in ("Edit", "Write", "MultiEdit"):
            result = edit(repo, target, tool=tool)
            assert result.code == 2 and "only loom.py and git write there" in result.stderr, (target, tool)
    claim()
    assert edit(repo, "loom/.state/claims/slice__tl-b1n.1.toml").code == 2  # even with a claim


def write_tool(repo: Path, file_path: str, cwd: Path | None = None) -> int:
    payload = {"tool_name": "Write", "tool_input": {"file_path": file_path}}
    return hook(cwd or repo, "pre-tool-use", payload).code


def test_forged_claim_file_blocked_through_an_ancestor_case_alias(repo: Path) -> None:
    """`/PRIVATE/VAR/...` names the same folder on a case-insensitive disk; the block still holds."""
    for rel in ("loom/.state/claims/slice__tl-b1n.1.toml", ".git/loom/claims/slice__tl-b1n.1.sha256"):
        alias = str(repo.resolve() / rel).upper()
        assert write_tool(repo, alias) == 2, alias


def test_forged_claim_file_seal_blocked_in_a_linked_worktree(repo: Path, tmp_path_factory) -> None:
    tree = tmp_path_factory.mktemp("wt") / "w"
    git(repo, "worktree", "add", "-q", "-b", "wt-branch", str(tree))
    git_dir = git(tree, "rev-parse", "--absolute-git-dir").strip()
    assert "worktrees" in git_dir
    assert write_tool(repo, f"{git_dir}/loom/claims/wt-branch.sha256", cwd=tree) == 2
    # across checkouts, both ways: claim files and seals of the other checkout
    assert write_tool(repo, f"{git_dir}/loom/claims/wt-branch.sha256", cwd=repo) == 2
    assert write_tool(repo, str(repo / ".git" / "loom" / "claims" / "slice__tl-b1n.1.sha256"), cwd=tree) == 2
    assert write_tool(repo, str(tree / ".git"), cwd=tree) == 2  # the worktree's own git-dir pointer
    assert write_tool(repo, str(tree / ".git"), cwd=repo) == 2  # ... and from another checkout
    assert write_tool(repo, str(tree / ".GIT"), cwd=repo) == 2
    assert write_tool(repo, str(tree / "loom" / ".state" / "claims" / "wt-branch.toml"), cwd=repo) == 2
