"""Bead, epic and issue templates and the friction log as a record."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import SCRIPT, loom

PLUGIN = SCRIPT.parent.parent
SECTIONS = (
    "## Problem",
    "## Why it matters",
    "## Where",
    "## Expected vs actual",
    "## Repro",
    "## Acceptance",
    "## Out of scope",
    "## Links",
    "<details><summary>Notes</summary>",
)


@pytest.mark.parametrize("name", ["bead.md", "epic.md", "issue.md"])
def test_issue_templates_hold_the_agreed_layout(name: str) -> None:
    text = (PLUGIN / "assets" / "templates" / name).read_text(encoding="utf-8")
    positions = [text.index(section) for section in SECTIONS]
    assert positions == sorted(positions), "sections out of order"
    assert 'never "none"' in text


def test_issue_templates_named_by_work_packages() -> None:
    skill = (PLUGIN / "skills" / "work-packages" / "SKILL.md").read_text(encoding="utf-8")
    assert "assets/templates/bead.md" in skill


FRICTION = """# loom dogfood log

### F-001 - 2026-12-12
- step: claim
- observed: the guard blocked a doc edit
- fix: narrow watch
- bead: tl-b1n.1

### F-002 - 2026-12-12
- step: close
- observed: the verdict was lost
- fix: store it
- bead: —
"""


def test_friction_entries_are_records_with_a_loose_end(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "loom" / "reports").mkdir(parents=True, exist_ok=True)
    (repo / "loom" / "reports" / "dogfood.md").write_text(FRICTION)
    capsys.readouterr()
    loom.main(["trace", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert [f["id"] for f in data["friction"]] == ["F-001", "F-002"]
    assert data["friction"][0]["fix"] == "narrow watch"
    loose = {(e["kind"], e["id"]) for e in data["loose_ends"]}
    assert ("friction-without-bead", "F-002") in loose
    assert ("friction-without-bead", "F-001") not in loose  # names a real bead
    loom.main(["trace", "--html"])
    page = (repo / "loom" / "reports" / "TRACE.html").read_text()
    assert "Friction log" in page and "narrow watch" in page
