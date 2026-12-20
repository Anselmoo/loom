"""#18 and #19: one owner round, and confirmation questions loom writes from the entry itself.

#19: `loom.py waiting` lists every item that waits for the owner (an amended confirmed D-entry,
an unconfirmed one-way D-entry, an open critic objection, a bead labelled `owner`, an unanswered
one-way question of the Brief) as a direct question, bundled by shared D, Q, REQ or bead, with
the affected beads, closed ones included. A bundle that blocks the claimed bead comes first.

#18: `loom.py decision-question D-NNN` writes the confirmation question from the entry's own
lines; `decision-confirm` refuses unless that question exists and still matches the entry.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import BEADS, git, loom

D002 = (
    "## D-002 — 2026-12-13\n- decision: the JSON keys are `rows` and `cols`, fixed from 1.0\n"
    "- answers: Q-02\n- door: one-way\n- reversal condition: a user script breaks on a renamed key\n"
    "- parents: D-001\n- research: research/Q-01.md\n"
    "- review: reversal is not observable in CI; check: grep -n reversal -> open\n"
    "- mode: provisional (agent)\n"
)


def decisions(repo: Path) -> Path:
    return repo / "loom" / "decisions"


def add_one_way_question(repo: Path) -> None:
    brief = repo / "loom" / "BRIEF.md"
    brief.write_text(brief.read_text() + "- Q-02: Are the JSON keys public? door: one-way — default: yes\n")
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(reqs.read_text().replace("- source: SC-1\n", "- source: SC-1, Q-02\n", 1))


def add_owner_bead(repo: Path, status: str = "blocked") -> None:
    extra = {
        "id": "tl-own",
        "title": "Ship the CSV reader without a header option",
        "issue_type": "task",
        "status": status,
        "labels": ["owner"],
        "spec_id": "REQ-IO-02",
    }
    closed = dict(BEADS[2], status="closed")
    lines = [BEADS[0], BEADS[1], closed, extra]
    (repo / "loom" / "work" / "beads.jsonl").write_text("\n".join(json.dumps(b) for b in lines) + "\n")


def waiting(capsys: pytest.CaptureFixture[str]) -> dict:
    capsys.readouterr()
    assert loom.main(["waiting", "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def ids(data: dict) -> list[list[str]]:
    return [[item["id"] for item in bundle["items"]] for bundle in data["bundles"]]


# ---------------------------------------------------------------- #19 waiting


def test_waiting_is_empty_on_a_complete_chain(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert waiting(capsys) == {"count": 0, "bundles": []}
    assert loom.main(["waiting"]) == 0
    assert "waiting for the owner: 0" in capsys.readouterr().out


def test_waiting_collects_every_kind_as_a_direct_question(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_one_way_question(repo)
    (decisions(repo) / "D-002.md").write_text(D002)
    add_owner_bead(repo)
    data = waiting(capsys)
    kinds = sorted(item["kind"] for bundle in data["bundles"] for item in bundle["items"])
    assert kinds == ["objection-open", "owner-bead", "unconfirmed-one-way"]  # D-002 answers Q-02
    assert data["count"] == 3
    for bundle in data["bundles"]:
        for item in bundle["items"]:
            assert item["question"].splitlines()[0].endswith("?") and item["proposed"]


def test_waiting_lists_an_unanswered_one_way_question_but_not_a_two_way_one(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_one_way_question(repo)
    brief = repo / "loom" / "BRIEF.md"
    brief.write_text(brief.read_text() + "- Q-03: Trim spaces? door: two-way — default: no\n")
    items = [item for bundle in waiting(capsys)["bundles"] for item in bundle["items"]]
    assert [(i["id"], i["kind"], i["proposed"]) for i in items] == [("Q-02", "question-one-way", "yes")]


def test_waiting_bundles_by_inner_dependency_parents_first(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """D-002 names D-001 as parent; the amended D-001 and D-002 are one bundle, D-001 first."""
    add_one_way_question(repo)
    (decisions(repo) / "D-002.md").write_text(D002)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: D-002")
    d001 = decisions(repo) / "D-001.md"
    d001.write_text(d001.read_text().replace("the first row is a header", "the first row is data"))
    git(repo, "commit", "-qam", "amend D-001")
    data = waiting(capsys)
    assert ids(data) == [["D-001", "D-002", "D-002"]]
    assert [i["kind"] for i in data["bundles"][0]["items"]][0] == "review-open"


def test_waiting_names_closed_beads_an_answer_can_reopen(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_one_way_question(repo)
    add_owner_bead(repo)
    data = waiting(capsys)
    beads = {b["id"]: b["status"] for bundle in data["bundles"] for b in bundle["beads"]}
    assert beads.get("tl-two") == "closed"
    assert ids(data) == [["Q-02", "tl-own"]]  # both reach REQ-IO-02


def test_waiting_puts_a_bundle_blocking_the_claim_first(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    add_owner_bead(repo)  # REQ-IO-02, not the claimed bead's chain
    d001 = decisions(repo) / "D-001.md"
    d001.write_text(
        d001.read_text().replace("- door: two-way", "- door: one-way").replace("- mode: confirmed (t)\n", "")
    )
    data = waiting(capsys)
    assert [b["urgent"] for b in data["bundles"]] == [True, False]
    assert ids(data)[0] == ["D-001"]


def test_status_shows_the_block_and_brief_only_the_count(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from loomlib.status import brief_lines

    add_owner_bead(repo)
    capsys.readouterr()
    assert loom.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "waiting for the owner: 1 item(s) in 1 bundle(s)" in out and "tl-own" in out
    lines = brief_lines(repo, repo / "loom")
    assert any(line.startswith("loom: waiting for the owner: 1") for line in lines)
    assert not any("tl-own" in line for line in lines)


# ---------------------------------------------------------------- #18 decision-question


def test_decision_question_quotes_the_entry_lines_verbatim(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (decisions(repo) / "D-002.md").write_text(D002)
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) == 0
    out = capsys.readouterr().out
    for line in D002.splitlines():
        if line.startswith(("- decision:", "- door:", "- reversal condition:", "- review:")):
            assert line in out.splitlines()
    assert "- mode:" not in out  # every hashed field is quoted; the mode is not hashed
    assert (repo / "loom" / ".state" / "questions" / "D-002.txt").read_text() == out


def test_decision_question_shows_a_missing_door_and_reversal(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = D002.replace("- door: one-way\n", "").replace(
        "- reversal condition: a user script breaks on a renamed key\n", ""
    )
    (decisions(repo) / "D-002.md").write_text(text)
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) == 0
    out = capsys.readouterr().out
    assert "- door: (missing: counts as one-way)" in out
    assert "- reversal condition: (missing)" in out


def test_confirm_refuses_without_a_question(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (decisions(repo) / "D-002.md").write_text(D002)
    capsys.readouterr()
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) != 0
    assert "decision-question D-002" in capsys.readouterr().err
    assert "mode: confirmed" not in (decisions(repo) / "D-002.md").read_text()


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("a user script breaks on a renamed key", "users complain"),  # reworded reversal
        (
            "- mode: provisional (agent)\n",
            "- review: stores keys in a file format -> open\n- mode: provisional (agent)\n",
        ),
    ],
    ids=["reversal-reworded", "review-added"],
)
def test_confirm_refuses_when_the_entry_changed_after_the_question(
    repo: Path, capsys: pytest.CaptureFixture[str], old: str, new: str
) -> None:
    path = decisions(repo) / "D-002.md"
    path.write_text(D002)
    assert loom.main(["decision-question", "D-002"]) == 0
    path.write_text(D002.replace(old, new))
    capsys.readouterr()
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) != 0
    assert "changed since" in capsys.readouterr().err
    assert "mode: confirmed" not in path.read_text()


def test_confirm_after_the_question_confirms_and_clears_it(repo: Path) -> None:
    path = decisions(repo) / "D-002.md"
    path.write_text(D002)
    assert loom.main(["decision-question", "D-002"]) == 0
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) == 0
    assert "- mode: confirmed (t)" in path.read_text()
    assert not (repo / "loom" / ".state" / "questions" / "D-002.txt").exists()


# ---------------------------------------------------------------- confirm and waiting edge cases


def test_confirm_refuses_reordered_review_lines_with_a_message(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = decisions(repo) / "D-002.md"
    two = D002.replace("- mode:", "- review: keys may collide -> open\n- mode:")
    path.write_text(two)
    assert loom.main(["decision-question", "D-002"]) == 0
    lines = two.splitlines()
    i, j = (n for n, line in enumerate(lines) if line.startswith("- review:"))
    lines[i], lines[j] = lines[j], lines[i]
    path.write_text("\n".join(lines) + "\n")
    capsys.readouterr()
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) != 0
    assert "changed since" in capsys.readouterr().err


def test_a_repeated_decision_id_is_refused(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (decisions(repo) / "D-002.md").write_text(
        D002 + "\n## D-003 — x\n- decision: c\n\n## D-002 — again\n- decision: b\n"
    )
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) != 0
    assert "D-002" in capsys.readouterr().err


def test_confirm_keeps_crlf_line_endings_of_sibling_entries(repo: Path) -> None:
    path = decisions(repo) / "D-002.md"
    sibling = "## D-003 — x\r\n- decision: c\r\n"
    path.write_bytes((D002.replace("\n", "\r\n") + "\r\n" + sibling).encode())
    assert loom.main(["decision-question", "D-002"]) == 0
    assert loom.main(["decision-confirm", "D-002", "--by", "t"]) == 0
    data = path.read_bytes()
    assert sibling.encode() in data and b"- mode: confirmed (t)\r\n" in data


def test_decision_question_is_refused_in_a_coordination_product(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from loomlib import review

    (decisions(repo) / "D-002.md").write_text(D002)
    monkeypatch.setattr(review, "configuration", lambda _repo: {"project": "tally"})
    capsys.readouterr()
    assert loom.main(["decision-question", "D-002"]) != 0
    assert "source repository" in capsys.readouterr().err


def park_record(repo: Path, bead: str, reason: str | None) -> None:
    folder = repo / "loom" / "evidence" / bead
    folder.mkdir(parents=True, exist_ok=True)
    park = f'\n[park]\nreason = "{reason}"\nat = "2026-12-20T00:00:00Z"\n' if reason else ""
    folder.joinpath("record.toml").write_text(f'schema = "evidence/2"\nbead = "{bead}"\n{park}')


def test_owner_bead_asks_its_parked_question(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_owner_bead(repo)
    park_record(repo, "tl-own", "May CSV headers be optional?")
    items = [i for b in waiting(capsys)["bundles"] for i in b["items"]]
    assert [i["question"] for i in items] == ["May CSV headers be optional?"]


def test_resumed_owner_bead_is_not_waiting(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_owner_bead(repo)
    park_record(repo, "tl-own", None)  # the record exists and is no longer parked
    assert waiting(capsys)["count"] == 0


def test_two_way_overnight_answer_waits_for_the_owner(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = D002.replace("- door: one-way", "- door: two-way").replace("- review: reversal", "- note: reversal")
    (decisions(repo) / "D-002.md").write_text(text)
    kinds = [(i["id"], i["kind"]) for b in waiting(capsys)["bundles"] for i in b["items"]]
    assert kinds == [("D-002", "agent-answer")]


def test_owner_bead_the_claim_is_blocked_by_is_urgent(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    add_owner_bead(repo)
    export = repo / "loom" / "work" / "beads.jsonl"
    lines = [json.loads(line) for line in export.read_text().splitlines()]
    lines[0]["dependencies"] = [{"depends_on_id": "tl-own", "type": "blocks"}]
    export.write_text("\n".join(json.dumps(b) for b in lines) + "\n")
    data = waiting(capsys)
    assert data["bundles"][0]["urgent"] is True and ids(data)[0] == ["tl-own"]


def test_objections_come_before_the_confirmation_of_the_same_entry(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (decisions(repo) / "D-002.md").write_text(D002)
    kinds = [i["kind"] for b in waiting(capsys)["bundles"] for i in b["items"]]
    assert kinds == ["objection-open", "unconfirmed-one-way"]


def test_morning_card_shows_the_confirmation_question(repo: Path) -> None:
    from loomlib.pages import morning_items
    from loomlib.trace import build

    (decisions(repo) / "D-002.md").write_text(D002)
    card = next(i for i in morning_items(build(repo, repo / "loom"), repo / "loom") if i["id"] == "D-002")
    assert "- door: one-way" in card["exact"] and "- decision:" in card["exact"]


def test_urgent_item_comes_before_an_unfinished_close(repo: Path) -> None:
    from loomlib.status import next_command

    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    d001 = decisions(repo) / "D-001.md"
    d001.write_text(
        d001.read_text().replace("- door: two-way", "- door: one-way").replace("- mode: confirmed (t)\n", "")
    )
    assert next_command(repo, repo / "loom") == "/loom:loom-decide"
