"""loom-7, REQ-EVID-02, D-002: old evidence/1 records stay readable.

check (`problems_of`), trace, seal and verdict accept an evidence/1 record such as the one in
the trace fixture. `L close` on a resumed evidence/1 record rewrites it as evidence/2: the old
before tails come from before.txt and criterion-N-before.txt (last 40 lines), and every .txt
file in the folder is removed, so the folder holds record.toml (plus verdict.md) only.
"""

from __future__ import annotations

import shutil
import tomllib
from pathlib import Path

import pytest
from conftest import FAILING_TEST, git, loom

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "complete"
EVIDENCE = Path("loom") / "evidence" / "tl-b1n.1"
OLD_TXT = ("before.txt", "criterion-1-before.txt", "after.txt", "neighbour.txt", "criterion-1.txt")


def record(repo: Path) -> dict:
    return tomllib.loads((repo / EVIDENCE / "record.toml").read_text())


@pytest.fixture
def chain(repo: Path) -> Path:
    """The trace fixture, whose tl-b1n.1 record is evidence/1, committed as the loom root."""
    shutil.rmtree(repo / "loom")
    shutil.copytree(FIXTURE, repo / "loom")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: chain fixture")
    return repo / "loom"


def test_evidence1_fixture_has_no_schema_problem(repo: Path, chain: Path) -> None:
    rec = record(repo)
    assert rec["schema"] == "evidence/1"
    assert loom.problems_of(rec, repo, chain, require_verdict=False) == []


def test_evidence1_check_and_trace_accept_the_fixture(
    repo: Path, chain: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert loom.main(["check", "--bead", "tl-b1n.1", "--base", "main", "--paths", "loom/"]) == 0
    assert "evidence ok" in capsys.readouterr().out
    assert loom.main(["trace", "--strict"]) == 0


def test_evidence1_seal_and_verdict_accept_the_fixture(repo: Path, chain: Path, tmp_path_factory) -> None:
    assert loom.main(["seal", "tl-b1n.1"]) == 0
    report = tmp_path_factory.mktemp("v") / "verdict.md"
    report.write_text("PASS\n")
    assert loom.main(["verdict", "tl-b1n.1", "PASS", "--report", str(report)]) == 0
    rec = record(repo)
    assert rec["verdict"]["value"] == "PASS"
    assert loom.problems_of(rec, repo, chain, require_verdict=True) == []


def make_evidence1(repo: Path, before_lines: int = 60, with_before_txt: bool = True) -> None:
    """Turn a freshly opened and amended record into a parked evidence/1 record with .txt files."""
    folder = repo / EVIDENCE
    rec = record(repo)
    rec["schema"] = "evidence/1"
    rec["before"].pop("output", None)
    for criterion in rec.get("criteria", []):
        criterion.pop("before_output", None)
    (folder / "record.toml").write_text(loom.dump_toml(rec))
    lines = [f"old before line {i}" for i in range(before_lines)] + ["[exit 1]"]
    if with_before_txt:
        (folder / "before.txt").write_text("\n".join(lines) + "\n")
    (folder / "criterion-1-before.txt").write_text("$ test -f src/extra.txt\nold criterion output\n[exit 1]\n")
    for name in ("after.txt", "neighbour.txt", "criterion-1.txt"):
        (folder / name).write_text(f"stale {name}\n")
    assert loom.main(["park", "tl-b1n.1", "--reason", "old run"]) == 0


def resume_and_finish(repo: Path) -> int:
    assert loom.main(["claim", "tl-b1n.1"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "src" / "extra.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")
    return loom.main(["close", "tl-b1n.1"])


def test_evidence1_resumed_bead_closes_into_evidence2(repo: Path) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    assert loom.main(["amend", "tl-b1n.1", "--run", "test -f src/extra.txt", "--why", "found mid-bead"]) == 0
    make_evidence1(repo)
    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == sorted(["record.toml", *OLD_TXT])

    assert resume_and_finish(repo) == 0

    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == ["record.toml"]
    rec = record(repo)
    assert rec["schema"] == "evidence/2"
    before = rec["before"]["output"].splitlines()
    assert len(before) == 40
    assert before[-1] == "[exit 1]" and before[0] == "old before line 21"
    criterion = rec["criteria"][0]
    assert "old criterion output" in criterion["before_output"]
    assert "[exit 0]" in criterion["after_output"] and "[exit 0]" in rec["after"]["output"]


def test_evidence1_resumed_bead_without_before_txt_still_closes(repo: Path) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    assert loom.main(["amend", "tl-b1n.1", "--run", "test -f src/extra.txt", "--why", "found mid-bead"]) == 0
    make_evidence1(repo, with_before_txt=False)

    assert resume_and_finish(repo) == 0

    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == ["record.toml"]
    rec = record(repo)
    assert rec["schema"] == "evidence/2" and rec["before"]["output"] == ""
    assert "old criterion output" in rec["criteria"][0]["before_output"]


def test_evidence1_then_verdict_leaves_two_files(repo: Path, tmp_path_factory) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    assert loom.main(["amend", "tl-b1n.1", "--run", "test -f src/extra.txt", "--why", "found mid-bead"]) == 0
    make_evidence1(repo, before_lines=3)
    assert resume_and_finish(repo) == 0
    report = tmp_path_factory.mktemp("v") / "verdict.md"
    report.write_text("PASS\n")
    assert loom.main(["verdict", "tl-b1n.1", "PASS", "--report", str(report)]) == 0
    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == ["record.toml", "verdict.md"]
    assert record(repo)["before"]["output"].splitlines()[0] == "old before line 0"
