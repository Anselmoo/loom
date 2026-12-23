"""`- superseded by: D-NNN`: a replaced decision stops a claim and names the decision in force.

Before this field a replacement lived in a `- note:` line, which no command reads, so a requirement
could still rest on the replaced decision.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import loom

NEW = (
    "## D-002 — 2026-12-20\n- decision: the first row is data unless --header is given\n"
    "- answers: Q-01\n- door: two-way\n- reversal condition: a file with a header\n"
    "- parents: D-001\n- mode: confirmed (t)\n"
)


def entry(repo: Path, d_id: str) -> Path:
    return repo / "loom" / "decisions" / f"{d_id}.md"


def replace(repo: Path, by: str = "D-002", new: str = NEW) -> None:
    """Mark D-001 as superseded and write the entry that replaces it."""
    old = entry(repo, "D-001")
    old.write_text(old.read_text() + f"- superseded by: {by}\n")
    if new:
        entry(repo, "D-002").write_text(new)


def cite(repo: Path, source: str) -> None:
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(reqs.read_text().replace("- source: SC-1, Q-01\n", f"- source: {source}\n"))


def claim(capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    code = loom.main(["claim", "tl-b1n.1", "--no-bd"])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def loose(repo: Path, capsys: pytest.CaptureFixture[str]) -> list[tuple[str, str]]:
    capsys.readouterr()
    loom.main(["trace", "--json"])
    return [(e["kind"], e["id"]) for e in json.loads(capsys.readouterr().out)["loose_ends"]]


def test_claim_refuses_a_replaced_decision_and_names_the_one_in_force(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cite(repo, "SC-1, D-001")
    replace(repo)
    code, out = claim(capsys)
    assert code != 0
    assert "D-001 (source of REQ-IO-01) is superseded by D-002" in out
    assert "`source:`" in out
    assert not (repo / "loom" / "evidence" / "tl-b1n.1").exists()
    cite_new = repo / "loom" / "requirements" / "io.md"
    cite_new.write_text(cite_new.read_text().replace("SC-1, D-001", "SC-1, D-002"))
    assert claim(capsys)[0] == 0


def test_claim_names_the_end_of_a_chain_of_replacements(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cite(repo, "SC-1, D-001")
    replace(repo, new=NEW + "- superseded by: D-003\n")
    entry(repo, "D-003").write_text(NEW.replace("D-002", "D-003").replace("D-001", "D-002"))
    code, out = claim(capsys)
    assert code != 0 and "is superseded by D-003" in out


def test_a_decision_split_in_two_names_both(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cite(repo, "SC-1, D-001")
    replace(repo, by="D-002, D-003")
    entry(repo, "D-003").write_text(NEW.replace("D-002", "D-003"))
    assert "is superseded by D-002, D-003" in claim(capsys)[1]


def test_a_question_is_judged_by_the_decision_in_force(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The requirement cites Q-01, not the decision: nothing to fix there, but the new entry counts."""
    replace(repo, new=NEW.replace("two-way", "one-way").replace("confirmed (t)", "provisional"))
    code, out = claim(capsys)
    assert code != 0 and "D-002" in out and "D-001 (answers" not in out
    entry(repo, "D-002").write_text(NEW)
    assert claim(capsys)[0] == 0


def test_a_question_follows_a_replacement_that_does_not_answer_it(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replace(repo, new=NEW.replace("- answers: Q-01\n", "- answers: SC-1\n").replace("two-way", "one-way"))
    code, out = claim(capsys)  # one-way without research: D-002 itself blocks
    assert code != 0 and "D-002 (answers Q-01)" in out


def test_replacing_a_confirmed_decision_needs_the_owner(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A provisional two-way entry may be claimed on, but not when it overrules the owner."""
    replace(repo, new=NEW.replace("confirmed (t)", "provisional"))
    code, out = claim(capsys)
    assert code != 0
    assert "D-002 (answers Q-01) replaces D-001, which the owner confirmed" in out
    old = entry(repo, "D-001")
    old.write_text(old.read_text().replace("confirmed (t)", "provisional"))
    assert claim(capsys)[0] == 0


@pytest.mark.parametrize(
    ("by", "new"),
    [("D-002", NEW + "- superseded by: D-001\n"), ("the newer entry", ""), ("D-001", "")],
    ids=["cycle", "no-id", "itself"],
)
@pytest.mark.parametrize("source", ["SC-1, D-001", "SC-1, Q-01"])
def test_a_replacement_that_leads_nowhere_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str], by: str, new: str, source: str
) -> None:
    cite(repo, source)
    replace(repo, by=by, new=new)
    code, out = claim(capsys)
    assert code != 0 and "names no decision in force" in out
    assert ("decision-superseded", "D-001") in loose(repo, capsys)


def test_a_missing_replacement_is_refused_and_dangling(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    replace(repo, by="D-009", new="")
    code, out = claim(capsys)
    assert code != 0 and "D-009 (answers Q-01) does not exist" in out
    assert ("dangling", "D-001") in loose(repo, capsys)


@pytest.mark.parametrize("value", ["—", "-", ""])
def test_an_empty_field_replaces_nothing(repo: Path, capsys: pytest.CaptureFixture[str], value: str) -> None:
    cite(repo, "SC-1, D-001")
    replace(repo, by=value, new="")
    assert claim(capsys)[0] == 0
    assert "decision-superseded" not in [kind for kind, _ in loose(repo, capsys)]


def test_trace_flags_the_citing_requirement_not_the_replaced_decision(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cite(repo, "SC-1, D-001")
    replace(repo, new=NEW.replace("- parents: D-001\n", "- parents: —\n"))
    found = loose(repo, capsys)
    assert ("decision-superseded", "REQ-IO-01") in found
    cite_new = repo / "loom" / "requirements" / "io.md"
    cite_new.write_text(cite_new.read_text().replace("SC-1, D-001", "SC-1, D-002"))
    found = loose(repo, capsys)
    assert not [end for end in found if end[0] in ("decision-superseded", "decision-uncited")]


@pytest.mark.parametrize("hashed", [False, True], ids=["legacy", "review-hash"])
def test_marking_a_decision_does_not_reopen_its_confirmation(
    repo: Path, capsys: pytest.CaptureFixture[str], hashed: bool
) -> None:
    from loomlib.review import blocks, review_open

    if hashed:
        assert loom.main(["decision-question", "D-001"]) == 0
        assert loom.main(["decision-confirm", "D-001", "--by", "t"]) == 0
    replace(repo)
    path = entry(repo, "D-001")
    assert not review_open(repo, repo / "loom", path, "D-001", blocks(path.read_text())["D-001"])


def test_marking_keeps_a_whole_entry_hash_from_before_v2() -> None:
    from loomlib.review import digest

    body = "## D-001 — 2026-12-12\n- decision: a\n- mode: confirmed (t)"
    assert digest(body + "\n- superseded by: D-002") == digest(body)
    assert digest(body + "\n- reason: b") != digest(body)


def test_a_replaced_decision_asks_the_owner_nothing(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from loomlib.pages import morning_items
    from loomlib.trace import build

    old = entry(repo, "D-001")
    text = old.read_text().replace("two-way", "one-way").replace("confirmed (t)", "provisional (agent)")
    old.write_text(text + "- review: too narrow; check: x -> open\n")

    def asked() -> list[str]:
        capsys.readouterr()
        assert loom.main(["waiting", "--json"]) == 0
        return [i["id"] for b in json.loads(capsys.readouterr().out)["bundles"] for i in b["items"]]

    def overnight() -> list[str]:
        return [i["id"] for i in morning_items(build(repo, repo / "loom"), repo / "loom")]

    assert "D-001" in asked() and overnight() == ["D-001"]
    replace(repo)
    assert "D-001" not in asked() and overnight() == []
