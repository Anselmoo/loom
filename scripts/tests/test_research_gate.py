"""The research gate: a one-way decision rests on research that measured something.

A one-way or unknown-door D-entry names a research file whose `## Basis` has a `measured:` line
with a result, or `measured: none: <reason>` when nothing can be measured. A hypothesis
("not measured", an empty line, the template placeholder, no line at all) keeps the question
open: trace reports `research-unmeasured`, the claim gate refuses, and `decision-question`
writes no question, so the owner is never asked to confirm a hypothesis. A two-way entry
needs no research file.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import loom

from loomlib.trace import build


def d001(repo: Path) -> Path:
    return repo / "loom" / "decisions" / "D-001.md"


def one_way(repo: Path, research: str | None = None) -> None:
    """Make the fixture's confirmed D-001 one-way, optionally naming a research file."""
    text = d001(repo).read_text().replace("- door: two-way", "- door: one-way")
    text = text.replace("- research: research/Q-01.md\n", "" if research is None else f"- research: {research}\n")
    d001(repo).write_text(text)


def write_research(repo: Path, basis: str, rel: str = "research/Q-01.md") -> None:
    path = repo / "loom" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# Q-01 research\n\n## Basis\n{basis}\n## Notes\n- 2026-12-20: first pass\n")


def loose(repo: Path) -> list[dict]:
    return [e for e in build(repo, repo / "loom").loose if e["id"] == "D-001" and e["kind"].startswith("research")]


def claim_out(repo: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    code = loom.main(["claim", "tl-b1n.1", "--no-bd"])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


MEASURED = (
    "- derivation: one list keeps the order\n- measured: 40 of 40 sample files parse (`python probe.py samples/`)\n"
)
NONE = "- derivation: the format is a convention\n- measured: none: a file name, nothing to measure\n"


def test_two_way_needs_no_research(repo: Path) -> None:
    assert loose(repo) == []
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0


def test_one_way_without_research_is_refused(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    one_way(repo)
    assert [e["kind"] for e in loose(repo)] == ["research-unmeasured"]
    code, out = claim_out(repo, capsys)
    assert code != 0 and "D-001" in out and "research" in out


@pytest.mark.parametrize(
    "basis",
    [
        "- derivation: one list keeps the order\n- measured: not measured\n",
        "- derivation: one list keeps the order\n- measured: Not measured yet\n",
        "- derivation: one list keeps the order\n- measured:\n",
        "- derivation: one list keeps the order\n- measured: <result> (`<probe command>`)\n",
        "- derivation: one list keeps the order\n",  # no measured line at all
        "- derivation: one list keeps the order\n- measured: none:\n",  # none without a reason
        MEASURED + "- measured: not measured\n",  # one hypothesis among results is still one
    ],
)
def test_one_way_with_a_hypothesis_is_refused(repo: Path, capsys: pytest.CaptureFixture[str], basis: str) -> None:
    write_research(repo, basis)
    one_way(repo, "research/Q-01.md")
    assert [e["kind"] for e in loose(repo)] == ["research-unmeasured"]
    code, out = claim_out(repo, capsys)
    assert code != 0 and "measured" in out


def test_unknown_door_counts_as_one_way(repo: Path) -> None:
    text = d001(repo).read_text().replace("- door: two-way\n", "").replace("- research: research/Q-01.md\n", "")
    d001(repo).write_text(text)
    assert [e["kind"] for e in loose(repo)] == ["research-unmeasured"]


@pytest.mark.parametrize("basis", [MEASURED, NONE])
def test_measured_or_none_with_reason_passes(repo: Path, basis: str) -> None:
    write_research(repo, basis)
    one_way(repo, "research/Q-01.md")
    assert loose(repo) == []
    # the edit reopened the confirmation; the owner sees the question and confirms again
    assert loom.main(["decision-question", "D-001"]) == 0
    assert loom.main(["decision-confirm", "D-001", "--by", "t"]) == 0
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0


def test_confirmation_does_not_lift_the_gate(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The failure this gate exists for: the owner had already accepted a hypothesis."""
    write_research(repo, "- measured: not measured\n")
    one_way(repo, "research/Q-01.md")
    assert "mode: confirmed" in d001(repo).read_text()
    code, _ = claim_out(repo, capsys)
    assert code != 0


def test_decision_question_refuses_a_hypothesis(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_research(repo, "- measured: not measured\n")
    one_way(repo, "research/Q-01.md")
    capsys.readouterr()
    assert loom.main(["decision-question", "D-001"]) != 0
    assert "measured" in capsys.readouterr().err
    assert not (repo / "loom" / ".state" / "questions" / "D-001.txt").exists()


def test_decision_question_quotes_none_reason(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_research(repo, "- measured: none: a file name, nothing to measure\n")
    one_way(repo, "research/Q-01.md")
    capsys.readouterr()
    assert loom.main(["decision-question", "D-001"]) == 0
    assert "- measured: none: a file name, nothing to measure" in capsys.readouterr().out


def test_every_research_file_must_hold(repo: Path) -> None:
    write_research(repo, MEASURED)
    write_research(repo, "- measured: not measured\n", "research/Q-01b.md")
    one_way(repo, "research/Q-01.md\n- research: research/Q-01b.md")
    [found] = loose(repo)
    assert found["kind"] == "research-unmeasured" and "Q-01b" in found["detail"]


def test_subsection_in_basis_does_not_end_it(repo: Path) -> None:
    """Only a level-two heading ends the Basis; a `###` inside it stays controlled text."""
    write_research(repo, "### Derivation\n- derivation: one list keeps the order\n- measured: not measured\n")
    one_way(repo, "research/Q-01.md")
    assert [e["kind"] for e in loose(repo)] == ["research-unmeasured"]


def test_missing_file_stays_research_missing(repo: Path) -> None:
    one_way(repo, "research/Q-99.md")
    assert [e["kind"] for e in loose(repo)] == ["research-missing"]
