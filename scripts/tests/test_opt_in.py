"""The hooks act only in a repo that opted in to loom; elsewhere they are silent and write nothing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import bash, git, hook, stop


@pytest.fixture
def plain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repo with src/ but no [tool.loom], no .loom.toml and no loom/ folder."""
    monkeypatch.delenv("LOOM_ROOT", raising=False)
    path = tmp_path / "plain"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.org")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    (path / "src").mkdir()
    (path / "src" / "a.py").write_text("x = 1\n")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "init")
    return path


def git_dir_files(repo: Path) -> set[str]:
    out = subprocess.run(["git", "-C", str(repo), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True)
    return {p.name for p in Path(out.stdout.strip()).iterdir()}


@pytest.mark.parametrize("event", ["session-start", "user-prompt-submit"])
def test_context_hooks_are_silent(plain: Path, event: str) -> None:
    before = git_dir_files(plain)
    result = hook(plain, event, {})
    assert (result.code, result.stdout, result.stderr) == (0, "", "")
    assert git_dir_files(plain) == before  # no loom-options.toml or any other file


def test_edit_of_src_is_not_guarded(plain: Path) -> None:
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(plain / "src" / "a.py")}}
    result = hook(plain, "pre-tool-use", payload)
    assert (result.code, result.stdout, result.stderr) == (0, "", "")


def test_commit_is_not_guarded(plain: Path) -> None:
    (plain / "src" / "b.py").write_text("y = 2\n")
    git(plain, "add", "src")
    result = bash(plain, "git commit -m x")
    assert (result.code, result.stdout, result.stderr) == (0, "", "")


def test_stop_is_silent(plain: Path) -> None:
    result = stop(plain, False)
    assert (result.code, result.stdout, result.stderr) == (0, "", "")


def test_an_empty_loom_toml_opts_in(plain: Path) -> None:
    (plain / ".loom.toml").write_text("[tool.loom]\n")
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(plain / "src" / "a.py")}}
    result = hook(plain, "pre-tool-use", payload)
    assert result.code == 2 and "no bead is claimed" in result.stderr
