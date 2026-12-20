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
    "- research: research/Q-02.md\n- data: samples/ sha256:" + "a" * 64 + "\n- mode: provisional\n"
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
    assert "- research: research/Q-02.md" in out and "- data: samples/ sha256:" in out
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


# ---------------------------------------------------------------- parsing and path edge cases


def test_a_spaced_field_name_and_a_continuation_line_reopen(repo: Path) -> None:
    confirmed_d002(repo)
    text = entry(repo).read_text()
    entry(repo).write_text(text.replace("- parents: D-001\n", "- parents: D-001\n- answers : Q-02\n"))
    assert review_status(repo) == "open"
    entry(repo).write_text(
        text.replace(
            "- reason: 0 renames in 40 sample files\n",
            "- reason: 0 renames in 40 sample files\n  but only for ASCII headers\n",
        )
    )
    assert review_status(repo) == "open"


def test_the_question_quotes_every_hashed_field(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    entry(repo).write_text(D002)
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) == 0
    out = capsys.readouterr().out.splitlines()
    for line in D002.splitlines():
        if line.startswith(("- reason:", "- answers:", "- parents:")):
            assert line in out


@pytest.mark.parametrize(
    "research_text",
    [RESEARCH + "\n## Basis\n- more\n", RESEARCH.replace("## Notes", " ## Notes")],
    ids=["two-basis", "indented-notes-heading"],
)
def test_basis_parsing_is_strict(repo: Path, research_text: str) -> None:
    from loomlib.review import basis

    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(research_text)
    found = basis(repo / "loom", "research/Q-02.md")
    if "two-basis" in research_text or research_text.count("## Basis") == 2:
        assert found is None  # ambiguous: trace reports research-missing
    else:
        assert found is not None and "snake_case" not in found


@pytest.mark.parametrize("absolute", [False, True], ids=["dotdot", "absolute"])
def test_research_outside_the_repo_is_missing(repo: Path, absolute: bool) -> None:
    from loomlib.review import basis

    outside = repo.parent / "outside.md"
    outside.write_text(RESEARCH)
    assert basis(repo / "loom", str(outside) if absolute else "../../outside.md") is None


def test_coordination_syncs_research_files() -> None:
    from loomlib.coordination import managed_path

    assert managed_path("research/Q-02.md")


def test_the_hash_is_the_same_under_another_loom_root(repo: Path) -> None:
    """Coordination keeps an entry under projects/<p>/ in the source and under loom/ in a product."""
    from loomlib.review import controlled_digest

    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    other = repo / "projects" / "tally" / "research" / "Q-02.md"
    other.parent.mkdir(parents=True)
    other.write_text(RESEARCH)
    here = controlled_digest(repo / "loom", D002)
    assert here == controlled_digest(repo / "projects" / "tally", D002)
    other.write_text(RESEARCH.replace("0 renames", "1 rename"))
    assert here != controlled_digest(repo / "projects" / "tally", D002)


@pytest.mark.parametrize(
    "change",
    [("-> rejected", "-> open"), ("- review: reversal", "- note: reversal")],
    ids=["flipped", "dropped"],
)
def test_a_changed_or_dropped_objection_reopens(repo: Path, change: tuple[str, str]) -> None:
    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    reviewed = D002.replace("- mode:", "- review: reversal condition untestable -> rejected\n- mode:")
    entry(repo).write_text(reviewed)
    assert loom.main(["decision-question", "D-002"]) == 0
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) == 0
    assert review_status(repo) is None
    text = entry(repo).read_text()
    assert change[0] in text
    entry(repo).write_text(text.replace(change[0], change[1], 1))
    assert review_status(repo) == "open"


# ---------------------------------------------------------------- fenced headings and the question hash


def test_a_heading_inside_a_code_fence_does_not_end_the_basis(repo: Path) -> None:
    from loomlib.review import basis

    research(repo).parent.mkdir(parents=True, exist_ok=True)
    fenced = RESEARCH.replace("## Notes", "```\n## Example\n```\n- retain data for 7 days\n\n## Notes")
    research(repo).write_text(fenced)
    found = basis(repo / "loom", "research/Q-02.md")
    assert found is not None and "retain data for 7 days" in found


def test_every_research_file_is_hashed_and_checked(repo: Path) -> None:
    confirmed_d002(repo)
    second = repo / "loom" / "research" / "Q-03.md"
    second.write_text(RESEARCH)
    text = (
        entry(repo)
        .read_text()
        .replace("- research: research/Q-02.md\n", "- research: research/Q-02.md\n- research: research/Q-03.md\n")
    )
    from loomlib.review import blocks, controlled_digest

    block = blocks(text)["D-002"]
    before = controlled_digest(repo / "loom", block)
    second.write_text(RESEARCH.replace("0 renames", "9 renames"))
    assert controlled_digest(repo / "loom", block) != before
    second.unlink()
    entry(repo).write_text(text)
    assert build(repo, repo / "loom").decisions["D-002"].get("research status") == "missing"


def test_the_hash_covers_exactly_the_question(repo: Path) -> None:
    import hashlib

    from loomlib.review import blocks, controlled_digest, question_text

    research(repo).parent.mkdir(parents=True, exist_ok=True)
    research(repo).write_text(RESEARCH)
    block = blocks(D002)["D-002"]
    shown = question_text("D-002", block, repo / "loom")
    assert controlled_digest(repo / "loom", block) == hashlib.sha256(shown.encode()).hexdigest()
