"""Question page and morning review page."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import loom

URL = re.compile(r"""(src|href)\s*=\s*["']https?:|fetch\(|\bimport\s*\(""")


def page_data(path: Path) -> dict:
    match = re.search(r"const DATA = (\{.*?\});\n", path.read_text(), re.S)
    assert match, "no data in the page"
    return json.loads(match.group(1))


def add_questions(repo: Path, count: int) -> None:
    brief = repo / "loom" / "BRIEF.md"
    lines = [f"- Q-{n:02d}: Shall loom do thing {n}? — default: yes, thing {n}" for n in range(10, 10 + count)]
    brief.write_text(brief.read_text() + "\n".join(lines) + "\n- Q-20: Cheap one? (door: two-way) — default: yes\n")
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(reqs.read_text() + "\n### REQ-IO-03 — Third\n- statement: three\n- source: SC-1, Q-10\n")


def test_questions_html_only_for_more_than_five(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_questions(repo, 3)  # 4 open: terminal only
    assert loom.main(["questions"]) == 0
    assert not (repo / "loom" / "reports" / "QUESTIONS.html").exists()


def test_questions_html_cards_groups_and_answer_bar(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_questions(repo, 6)
    assert loom.main(["questions"]) == 0
    page = repo / "loom" / "reports" / "QUESTIONS.html"
    html = page.read_text()
    assert '<html lang="en">' in html and 'role="status"' in html and "loom-theme" in html
    assert "--take:" in html and not URL.search(html)  # loom.css inlined, nothing from the network
    for part in ("What does this mean?", "Exact wording", "Accept all recommendations", "Copy answer block"):
        assert part in html
    data = page_data(page)
    items = {i["id"]: i for i in data["items"]}
    assert len(items) == 7
    assert items["Q-10"]["group"] == "one-way" and items["Q-20"]["group"] == "two-way"  # unknown door = one-way
    assert items["Q-10"]["change"] == "yes, thing 10"
    assert "REQ-IO-03" in items["Q-10"]["blocks"]


def test_overnight_morning_review_lists_the_beads_built_on_each_decision(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    decisions = repo / "loom" / "decisions"
    (decisions / "D-002.md").write_text(
        "## D-002 — 2026-12-12\n- decision: read xlsx with the csv reader\n- answers: Q-01\n- door: two-way\n"
        "- reversal condition: an xlsx file fails\n- mode: provisional (agent)\n"
    )
    (decisions / "D-003.md").write_text(
        "## D-003 — 2026-12-12\n- decision: drop the header flag\n- answers: Q-01\n"
        "- reversal condition: a user asks for it\n- mode: provisional (agent)\n"
    )
    assert loom.main(["morning"]) == 0
    page = repo / "loom" / "reports" / "MORNING.html"
    data = page_data(page)
    assert [i["id"] for i in data["items"]] == ["D-003", "D-002"]  # no door = one-way, first
    assert "tl-b1n.1" in data["items"][0]["blocks"]  # the bead built on REQ-IO-01, which cites Q-01
    assert '<html lang="en">' in page.read_text()
