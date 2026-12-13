"""loom-27, REQ-GATE-05: the test lock is mandatory and works after a resume.

Close exits 2, before it runs anything, when a `def test_` function (class methods included)
in a .py file that the acceptance or a criterion names, as a path or as the file part of a
`file.py::id`, has no lock in `[locks]`; the message names the first such function and the
amend that locks it. Files that do not exist are ignored.

A record that claim resumed after a park and that holds an `[after]` accepts `L amend`: the old
`[after]` moves to `[previous_after]`, the next close reruns everything, and `[close] runs` is
left as it is. A closed record that was not resumed still refuses the amend.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from conftest import git, loom

BEAD = "tl-b1n.1"
RECORD = Path("loom") / "evidence" / BEAD / "record.toml"
TESTS = "tests/test_feat.py"
NEW = "tests/test_new.py"
SHARED = """def test_a():
    assert True


class TestGroup:
    def test_m(self):
        assert True
"""
ADDED = "\n\ndef test_added():\n    assert True\n"
METHOD_ADDED = "\n    def test_added_method(self):\n        assert True\n"
FAILING_NEW = "def test_n():\n    assert False\n"


@pytest.fixture
def marker(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A file outside the repo that the acceptance command appends to on every run."""
    return tmp_path_factory.mktemp("m") / "runs.log"


@pytest.fixture
def shared(repo: Path) -> Path:
    """A committed test file with a plain and a class-method test function."""
    (repo / "tests").mkdir()
    path = repo / TESTS
    path.write_text(SHARED)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "test: shared file")
    return path


def acceptance(marker: Path, names: str = TESTS) -> str:
    """An acceptance command that names `names`, counts its runs and passes once finished."""
    return f"echo run >> {marker}; echo {names} && test -f src/feature.txt"


def criterion(names: str) -> str:
    """A criterion command naming `names` that passes once src/extra.txt exists."""
    return f"echo {names} && test -f src/extra.txt"


def record(repo: Path) -> dict:
    return tomllib.loads((repo / RECORD).read_text())


def runs_of(marker: Path) -> int:
    return len(marker.read_text().splitlines()) if marker.is_file() else 0


def finish(repo: Path, *names: str) -> None:
    """Create src/<name> for each name (default feature.txt), which makes the commands pass."""
    for name in names or ("feature.txt",):
        (repo / "src" / name).write_text("done\n")


def write_new(repo: Path, body: str = FAILING_NEW) -> None:
    (repo / "tests").mkdir(exist_ok=True)
    (repo / NEW).write_text(body)


def refused(repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Close, expect exit 2 with nothing run and nothing written; return stderr."""
    seen, before = runs_of(marker), (repo / RECORD).read_bytes()
    capsys.readouterr()
    assert loom.main(["close", BEAD]) == 2
    assert runs_of(marker) == seen
    assert (repo / RECORD).read_bytes() == before
    err = capsys.readouterr().err
    assert err.isascii() and all(c.isprintable() or c == "\n" for c in err)
    return err


def closed_then_parked(repo: Path, marker: Path) -> None:
    """Claim, finish, close green once, then park: a record with `[after]` and `[park]`."""
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0
    assert loom.main(["park", BEAD, "--reason", "owner wants one more criterion"]) == 0


def test_gate05_whole_file_acceptance_with_new_unlocked_test_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED + ADDED)
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{TESTS}::test_added" in err and "no lock" in err
    assert f"amend {BEAD} --run '{acceptance(marker)}' --why test-first" in err


def test_gate05_unlocked_class_method_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED + METHOD_ADDED)
    finish(repo)
    assert f"{TESTS}::test_added_method" in refused(repo, marker, capsys)


def test_gate05_file_created_after_claim_exits_2(repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker, NEW)]) == 0
    assert "locks" not in record(repo)
    write_new(repo)
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{NEW}::test_n" in err and "--why test-first" in err


def test_gate05_first_unlocked_function_is_named_with_a_count(
    repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker, NEW)]) == 0
    write_new(repo, FAILING_NEW + "\n\ndef test_o():\n    assert False\n")
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{NEW}::test_n and 1 more" in err
    assert f"{NEW}::test_o" not in err


def test_gate05_after_amend_test_first_close_runs(repo: Path, shared: Path, marker: Path) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    write_new(repo)
    assert loom.main(["amend", BEAD, "--run", criterion(NEW), "--why", "test-first"]) == 0
    assert f"{NEW}::test_n" in record(repo)["locks"]
    finish(repo, "feature.txt", "extra.txt")
    seen = runs_of(marker)
    assert loom.main(["close", BEAD]) == 0
    assert runs_of(marker) == seen + 1


def test_gate05_amend_test_first_locks_a_new_test_in_the_acceptance_file(
    repo: Path, shared: Path, marker: Path
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED + "\n\ndef test_added():\n    assert False\n")
    assert loom.main(["amend", BEAD, "--run", acceptance(marker), "--why", "test-first"]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_gate05_criterion_naming_an_unlocked_test_file_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    write_new(repo)
    assert loom.main(["amend", BEAD, "--run", criterion(NEW), "--why", "reviewer"]) == 0
    finish(repo, "feature.txt", "extra.txt")
    err = refused(repo, marker, capsys)
    assert f"{NEW}::test_n" in err
    assert f"--run '{criterion(NEW)}' --why test-first" in err


def test_gate05_criterion_naming_an_unlocked_test_id_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    missing_id = "tests/test_missing.py::test_ghost"
    assert loom.main(["amend", BEAD, "--run", criterion(missing_id), "--why", "reviewer"]) == 0
    finish(repo, "feature.txt", "extra.txt")
    err = refused(repo, marker, capsys)
    assert missing_id in err and "no lock" in err


def test_gate05_missing_named_file_is_ignored(repo: Path, marker: Path) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker, "tests/test_never_written.py")]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_gate05_neighbour_files_are_not_lock_checked(repo: Path, shared: Path, marker: Path) -> None:
    write_new(repo, "def test_other():\n    assert True\n")
    run = acceptance(marker, "src/none.py")
    assert loom.main(["claim", BEAD, "--run", run, "--neighbour", f"echo {NEW}"]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_gate05_resumed_record_with_after_accepts_amend_and_reruns(repo: Path, shared: Path, marker: Path) -> None:
    closed_then_parked(repo, marker)
    assert loom.main(["claim", BEAD]) == 0
    old_after = record(repo)["after"]
    write_new(repo)
    assert loom.main(["amend", BEAD, "--run", criterion(NEW), "--why", "test-first"]) == 0
    rec = record(repo)
    assert "after" not in rec and rec["previous_after"] == old_after
    assert rec["close"]["runs"] == 0
    assert rec["criteria"][-1]["before_exit"] != 0 and f"{NEW}::test_n" in rec["locks"]

    finish(repo, "extra.txt")
    seen = runs_of(marker)
    assert loom.main(["close", BEAD]) == 0
    rec = record(repo)
    assert runs_of(marker) == seen + 1
    assert rec["criteria"][-1]["after_exit"] == 0
    assert rec["close"]["runs"] == 1 and "resumed" not in rec


def test_gate05_closed_record_not_resumed_still_refuses_amend(
    repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker, "src/none.py")]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0
    before = (repo / RECORD).read_bytes()
    capsys.readouterr()
    assert loom.main(["amend", BEAD, "--run", criterion("x"), "--why", "reviewer"]) == 1
    assert "closed" in capsys.readouterr().err
    assert (repo / RECORD).read_bytes() == before


def test_gate05_resume_ends_at_the_next_close(repo: Path, marker: Path) -> None:
    closed_then_parked(repo, marker)
    assert loom.main(["claim", BEAD]) == 0
    assert "resumed" in record(repo)
    assert loom.main(["close", BEAD]) == 0
    before = (repo / RECORD).read_bytes()
    assert loom.main(["amend", BEAD, "--run", criterion("x"), "--why", "reviewer"]) == 1
    assert (repo / RECORD).read_bytes() == before


def test_gate05_parked_but_never_closed_record_is_not_marked(repo: Path, marker: Path) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker, "src/none.py")]) == 0
    assert loom.main(["park", BEAD, "--reason", "later"]) == 0
    assert loom.main(["claim", BEAD]) == 0
    assert "resumed" not in record(repo)
    assert loom.main(["amend", BEAD, "--run", criterion("x"), "--why", "reviewer"]) == 0
    assert "previous_after" not in record(repo)


def test_gate05_refused_amend_on_resumed_record_writes_nothing(repo: Path, marker: Path) -> None:
    closed_then_parked(repo, marker)
    assert loom.main(["claim", BEAD]) == 0
    before = (repo / RECORD).read_bytes()
    assert loom.main(["amend", BEAD, "--run", "true", "--why", "reviewer"]) == 1
    assert (repo / RECORD).read_bytes() == before
