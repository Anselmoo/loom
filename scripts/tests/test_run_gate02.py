"""one verifier round per close; a second `L verdict` on the same close exits 2 and writes nothing."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FAILING_TEST, git, loom

EVIDENCE = Path("loom") / "evidence" / "tl-b1n.1"


def closed_bead(repo: Path) -> None:
    """Open, build and close tl-b1n.1 so that a verdict is allowed."""
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")
    assert loom.main(["close", "tl-b1n.1"]) == 0


def report_file(folder: Path, text: str) -> Path:
    report = folder / "report.md"
    report.write_text(text)
    return report


def test_first_verdict_is_recorded(repo: Path, tmp_path: Path) -> None:
    closed_bead(repo)
    report = report_file(tmp_path, "PASS: first round\n")
    assert loom.main(["verdict", "tl-b1n.1", "PASS", "--report", str(report)]) == 0
    assert (repo / EVIDENCE / "verdict.md").read_text() == "PASS: first round\n"
    assert "[verdict]" in (repo / EVIDENCE / "record.toml").read_text()


@pytest.mark.parametrize("second", ["PASS", "CONCERNS"])
def test_second_verdict_exits_2_and_changes_nothing(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], second: str
) -> None:
    closed_bead(repo)
    first = report_file(tmp_path, "BLOCKING: first round\n")
    assert loom.main(["verdict", "tl-b1n.1", "BLOCKING", "--report", str(first)]) == 0
    record_before = (repo / EVIDENCE / "record.toml").read_bytes()
    verdict_before = (repo / EVIDENCE / "verdict.md").read_bytes()
    capsys.readouterr()

    again = tmp_path / "second.md"
    again.write_text("PASS: second round\n")
    assert loom.main(["verdict", "tl-b1n.1", second, "--report", str(again)]) == 2

    assert (repo / EVIDENCE / "record.toml").read_bytes() == record_before
    assert (repo / EVIDENCE / "verdict.md").read_bytes() == verdict_before
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1
    assert "BLOCKING" in err[0]
    assert "one verifier round per close; the owner decides a second" in err[0]
