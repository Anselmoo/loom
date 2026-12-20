"""Controlled and living text: the review hash covers only what a decision rests on.

A confirmation binds the decision fields (decision, answers, rejected alternatives, reason, door,
reversal condition, parents, research, data) and the `## Basis` of the linked research file. A
`- note:` line, other prose and the research file's `## Notes` are living text: they change
freely and never reopen a confirmation. A bare-hex review hash from before keeps its
whole-entry meaning until the owner confirms again.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import git, loom

from loomlib.trace import build

RESEARCH = (
    "# Q-02 research\n\n## Basis\n- derivation: keys follow the column names\n"
    "- measured: 0 renames in 40 sample files (`python probe.py samples/`)\n\n"
    "## Notes\n- tried snake_case first; dropped, the CSV headers already have the names\n"
)
D002 = (
    "## D-002 — 2026-12-13\n- decision: the JSON keys are the column names\n- answers: Q-01\n"
    "- reason: 0 renames in 40 sample files\n- door: one-way\n"
    "- reversal condition: a user script breaks on a renamed key\n- parents: D-001\n"
    "- research: loom/research/Q-02.md\n- data: samples/ sha256:" + "a" * 64 + "\n- mode: provisional\n"
)


def entry(repo: Path) -> Path:
    return repo / "loom" / "decisions" / "D-002.md"


def research(repo: Path) -> Path:
    return repo / "loom" / "research" / "Q-02.md"


def confirmed_d002(repo: Path) -> None:
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    entry(repo).write_text(D002)
    assert loom.main(["decision-question", "D-002"]) == 0
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) == 0


def review_status(repo: Path) -> str | None:
    return build(repo, repo / "loom").decisions["D-002"].get("review status")


def test_confirm_writes_a_v2_hash(repo: Path) -> None:
    confirmed_d002(repo)
    assert "- review hash: v2:" in entry(repo).read_text()
    assert review_status(repo) is None


def test_a_note_line_does_not_reopen_a_confirmation(repo: Path) -> None:
    confirmed_d002(repo)
    text = entry(repo).read_text().replace("- parents: D-001\n", "- parents: D-001\n- note: typo fixed in the title\n")
    entry(repo).write_text(text.replace("— 2026-12-13", "— 2026-12-13 (keys)"))
    assert review_status(repo) is None


def test_a_changed_reason_reopens_a_confirmation(repo: Path) -> None:
    confirmed_d002(repo)
    entry(repo).write_text(entry(repo).read_text().replace("0 renames", "2 renames"))
    assert review_status(repo) == "open"


def test_research_notes_are_living_but_the_basis_is_controlled(repo: Path) -> None:
    confirmed_d002(repo)
    research(repo).write_text(RESEARCH + "- asked a reviewer about camelCase; no\n")
    assert review_status(repo) is None
    research(repo).write_text(RESEARCH.replace("0 renames in 40", "0 renames in 4"))
    assert review_status(repo) == "open"


def test_a_bare_hex_hash_keeps_its_whole_entry_meaning(repo: Path) -> None:
    """Entries confirmed before v2 are not silently re-scoped."""
    from loomlib.review import digest

    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    body = D002.replace("- mode: provisional\n", "- mode: confirmed (t)")
    entry(repo).write_text(f"{body}\n- review hash: {digest(body)}\n")
    assert review_status(repo) is None
    entry(repo).write_text(entry(repo).read_text().replace("- parents: D-001\n", "- parents: D-001\n- note: x\n"))
    assert review_status(repo) == "open"


def test_trace_reports_missing_research_and_an_unpinned_data_line(repo: Path) -> None:
    entry(repo).write_text(D002.replace("sha256:" + "a" * 64, "on the shared drive"))
    kinds = {(end["kind"], end["id"]) for end in build(repo, repo / "loom").loose}
    assert ("research-missing", "D-002") in kinds
    assert ("data-unpinned", "D-002") in kinds
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text("# Q-02\n\n## Notes\n- only notes\n")
    kinds = {(end["kind"], end["id"]) for end in build(repo, repo / "loom").loose}
    assert ("research-missing", "D-002") in kinds  # a research file without `## Basis`


def test_question_quotes_the_pointers_and_the_basis(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    entry(repo).write_text(D002)
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) == 0
    out = capsys.readouterr().out
    assert "- research: loom/research/Q-02.md" in out and "- data: samples/ sha256:" in out
    assert "- measured: 0 renames in 40 sample files (`python probe.py samples/`)" in out
    assert "snake_case" not in out  # notes are living text, not part of the question


def test_confirm_refuses_when_the_basis_changed_after_the_question(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    entry(repo).write_text(D002)
    assert loom.main(["decision-question", "D-002"]) == 0
    research(repo).write_text(RESEARCH.replace("40 sample", "4 sample"))
    capsys.readouterr()
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) != 0
    assert "changed since" in capsys.readouterr().err


def test_committed_unchanged_entry_stays_closed(repo: Path) -> None:
    confirmed_d002(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "D-002")
    assert review_status(repo) is None
