"""An override never lifts a test lock, and says so instead of failing silently.

A paths override still lets the guard pass edits and commits of the covered files (useful when
tests/ is watched), so `override --paths` stays accepted. Close still refuses a changed or
vanished locked test; it names each active paths override that covers the test's file. The
override command itself prints a note when a given path covers a locked test of any record.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import git, loom

RUN = "test -f src/feature.txt && test -f tests/test_x.py"
TEST = "def test_a():\n    assert True\n"


@pytest.fixture
def locked(repo: Path) -> Path:
    """tl-b1n.1 open with a lock on tests/test_x.py::test_a."""
    (repo / "tests").mkdir()
    (repo / "tests" / "test_x.py").write_text(TEST)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "test: x")
    assert loom.main(["open", "tl-b1n.1", "--run", RUN]) == 0
    assert "tests/test_x.py::test_a" in (repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").read_text()
    return repo


def override(*scope: str) -> int:
    return loom.main(["override", "--who", "ann", "--why", "x", "--hours", "1", *scope])


def test_paths_override_on_a_locked_test_prints_a_note(locked: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert override("--paths", "tests/test_x.py") == 0
    err = capsys.readouterr().err
    assert (
        "loom: note: tests/test_x.py covers locked test(s) of tl-b1n.1: tests/test_x.py::test_a; "
        "an override lets the guard pass edits and commits but does not unlock a locked test"
    ) in err
    assert "tests/test_x.py" in (locked / "loom" / "overrides.toml").read_text()


def test_a_folder_or_glob_override_also_prints_the_note(locked: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert override("--paths", "tests/", "src/*.py") == 0
    err = capsys.readouterr().err
    assert "loom: note: tests/ covers locked test(s) of tl-b1n.1" in err
    assert "src/*.py" not in err


def test_branch_override_prints_no_lock_note(locked: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert override("--branch", "slice/*") == 0
    assert "locked test" not in capsys.readouterr().err


def test_close_names_the_override_that_does_not_unlock(locked: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = locked
    (repo / "tests" / "test_x.py").write_text("def test_a():\n    pass\n")
    (repo / "src" / "feature.txt").write_text("done\n")
    assert override("--paths", "tests/test_x.py") == 0
    assert override("--branch", "slice/*") == 0
    capsys.readouterr()
    assert loom.main(["close", "tl-b1n.1"]) == 2
    err = capsys.readouterr().err
    assert "locked test tests/test_x.py::test_a changed since it was locked" in err
    assert (
        "  override tests/test_x.py — ann: x (until " in err
        and ") covers tests/test_x.py but does not unlock locked tests; restore the test or park" in err
    )
    assert "branch slice/*" not in err


def test_close_without_an_override_has_no_override_line(locked: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (locked / "tests" / "test_x.py").unlink()
    (locked / "src" / "feature.txt").write_text("done\n")
    capsys.readouterr()
    assert loom.main(["close", "tl-b1n.1"]) == 2
    err = capsys.readouterr().err
    assert "vanished" in err and "override" not in err
