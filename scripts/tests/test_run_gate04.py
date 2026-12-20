"""loom-13, REQ-GATE-04, D-012 (revised): the acceptance test is locked per function.

Claim (open) hashes every existing `def test_<name>` in the .py files the acceptance command
names, from its first decorator line to its last line, into record.toml `[locks]`
("file::function" -> sha256). `L amend --run CMD --why test-first` adds the functions of CMD's
files that are not locked yet and never re-hashes a lock. Close exits 2 before it runs anything
when a locked function changed or vanished, or when the acceptance names a `::test_` id that no
lock covers. A new test in a locked (shared) file is allowed.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest
from conftest import git, loom

BEAD = "tl-b1n.1"
RECORD = Path("loom") / "evidence" / BEAD / "record.toml"
TESTS = "tests/test_feat.py"
SHARED = """import pytest


def helper():
    return 1


def test_a():
    assert helper() == 1


@pytest.mark.slow
def test_b():
    assert True


class TestGroup:
    def test_m(self):
        assert True
"""


@pytest.fixture
def marker(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A file outside the repo that the acceptance command appends to on every run."""
    return tmp_path_factory.mktemp("m") / "runs.log"


@pytest.fixture
def shared(repo: Path) -> Path:
    """A committed test file with plain, decorated and class-method test functions."""
    (repo / "tests").mkdir()
    path = repo / TESTS
    path.write_text(SHARED)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "test: shared file")
    return path


def acceptance(marker: Path, names: str = TESTS) -> str:
    return f"echo run >> {marker}; echo {names} && test -f src/feature.txt"


def record(repo: Path) -> dict:
    return tomllib.loads((repo / RECORD).read_text())


def runs_of(marker: Path) -> int:
    return len(marker.read_text().splitlines()) if marker.is_file() else 0


def finish(repo: Path) -> None:
    (repo / "src" / "feature.txt").write_text("done\n")


def refused(repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Close, expect exit 2 with nothing run and nothing written; return stderr."""
    seen, before = runs_of(marker), (repo / RECORD).read_bytes()
    capsys.readouterr()
    assert loom.main(["close", BEAD]) == 2
    assert runs_of(marker) == seen
    assert (repo / RECORD).read_bytes() == before
    return capsys.readouterr().err


def test_locked_test_claim_hashes_every_test_function(repo: Path, shared: Path, marker: Path) -> None:
    assert loom.main(["claim", BEAD, "--run", acceptance(marker)]) == 0
    locks = record(repo)["locks"]
    assert sorted(locks) == [f"{TESTS}::test_a", f"{TESTS}::test_b", f"{TESTS}::test_m"]
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) for v in locks.values())


def test_locked_test_unchanged_closes(repo: Path, shared: Path, marker: Path) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_locked_test_shared_file_gets_a_new_test_and_close_passes(repo: Path, shared: Path, marker: Path) -> None:
    """a new test in a named file needs a test-first amend."""
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED + "\n\ndef test_added_later():\n    assert True\n")
    assert loom.main(["amend", BEAD, "--run", acceptance(marker), "--why", "test-first"]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_locked_test_edited_exits_2(repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED.replace("assert helper() == 1", "assert True"))
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{TESTS}::test_a" in err and "changed" in err
    assert "test_b" not in err


def test_locked_test_renamed_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED.replace("def test_a():", "def test_a_renamed():"))
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{TESTS}::test_a" in err and "vanished" in err


def test_removed_test_exits_2(repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.unlink()
    finish(repo)
    err = refused(repo, marker, capsys)
    assert all(f"{TESTS}::{name}" in err for name in ("test_a", "test_b", "test_m"))


def test_locked_test_skip_decorator_added_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED.replace("def test_a():", "@pytest.mark.skip\ndef test_a():"))
    finish(repo)
    assert f"{TESTS}::test_a" in refused(repo, marker, capsys)


def test_locked_test_method_edited_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    method = "    def test_m(self):\n        "
    shared.write_text(SHARED.replace(method + "assert True", method + "pass"))
    finish(repo)
    assert f"{TESTS}::test_m" in refused(repo, marker, capsys)


def test_locked_test_unlocked_id_in_acceptance_exits_2(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker, f"{TESTS}::test_new")]) == 0
    assert f"{TESTS}::test_new" not in record(repo)["locks"]
    shared.write_text(SHARED + "\n\ndef test_new():\n    assert True\n")
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"{TESTS}::test_new" in err and "no lock" in err


def test_locked_test_node_ids_with_class_and_params_are_covered(repo: Path, shared: Path, marker: Path) -> None:
    names = f"{TESTS}::TestGroup::test_m {TESTS}::test_a[1]"
    assert loom.main(["open", BEAD, "--run", acceptance(marker, names)]) == 0
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_locked_test_amend_test_first_locks_the_new_failing_tests(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    new = repo / "tests" / "test_new.py"
    new.write_text("def test_n():\n    assert False\n")
    run = "echo tests/test_new.py::test_n && test -f src/extra.txt"
    assert loom.main(["amend", BEAD, "--run", run, "--why", "test-first"]) == 0
    locks = record(repo)["locks"]
    assert "tests/test_new.py::test_n" in locks and f"{TESTS}::test_a" in locks
    new.write_text("def test_n():\n    assert True\n")
    (repo / "src" / "extra.txt").write_text("done\n")
    finish(repo)
    assert "tests/test_new.py::test_n" in refused(repo, marker, capsys)


def test_locked_test_amend_test_first_never_rehashes_a_lock(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    locked = record(repo)["locks"][f"{TESTS}::test_a"]
    shared.write_text(SHARED.replace("assert helper() == 1", "assert True"))
    assert loom.main(["amend", BEAD, "--run", f"echo {TESTS} && false", "--why", "test-first"]) == 0
    assert record(repo)["locks"][f"{TESTS}::test_a"] == locked
    finish(repo)
    assert f"{TESTS}::test_a" in refused(repo, marker, capsys)


def test_locked_test_amend_without_test_first_locks_nothing(repo: Path, shared: Path, marker: Path) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    (repo / "tests" / "test_new.py").write_text("def test_n():\n    assert False\n")
    assert loom.main(["amend", BEAD, "--run", "echo tests/test_new.py && false", "--why", "reviewer"]) == 0
    assert "tests/test_new.py::test_n" not in record(repo)["locks"]


def test_locked_test_acceptance_without_test_files_has_no_locks(repo: Path, marker: Path) -> None:
    assert loom.main(["open", BEAD, "--run", acceptance(marker, "src/missing.py")]) == 0
    assert "locks" not in record(repo)
    finish(repo)
    assert loom.main(["close", BEAD]) == 0


def test_locked_test_keys_survive_a_toml_round_trip() -> None:
    data = {"bead": "x", "locks": {"scripts/tests/test_x.py::test_a": "0" * 64, "plain_key": "v"}}
    assert tomllib.loads(loom.dump_toml(data)) == data


def test_locked_test_edited_names_the_byte_for_byte_restore(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """#9: every lock of the file was taken at claim, so a whole-file checkout restores it."""
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    sha = record(repo)["before"]["sha"]
    shared.write_text(SHARED.replace("assert helper() == 1", "assert helper() == 1\n    assert helper() > 0"))
    finish(repo)
    err = refused(repo, marker, capsys)
    assert f"git checkout {sha} -- {TESTS}" in err
    assert "tests/test_feat_extra.py" in err


def test_locked_test_edited_after_amend_never_suggests_a_destructive_checkout(
    repo: Path, shared: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """#9: a test locked by amend is not in before.sha; a whole-file checkout would delete it."""
    assert loom.main(["open", BEAD, "--run", acceptance(marker)]) == 0
    shared.write_text(SHARED + "\n\ndef test_added_later():\n    assert True\n")
    assert loom.main(["amend", BEAD, "--run", acceptance(marker), "--why", "test-first"]) == 0
    shared.write_text(shared.read_text().replace("assert helper() == 1", "assert True"))
    finish(repo)
    err = refused(repo, marker, capsys)
    assert "git checkout" not in err or "test_added_later" in err
    assert "restore" in err
