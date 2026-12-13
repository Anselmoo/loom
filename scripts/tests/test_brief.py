"""Brainstorm leaves no homeless approaches and no invisible SC."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import SCRIPT, loom


def test_brief_template_approaches_section() -> None:
    text = (SCRIPT.parent.parent / "assets" / "templates" / "BRIEF.md").read_text()
    assert text.index("## Success criteria") < text.index("## Approaches") < text.index("## Open questions")
    assert "Strongest counter-argument" in text and "Switch if" in text


def test_sc_without_req_is_a_loose_end(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    brief = repo / "loom" / "BRIEF.md"
    brief.write_text(brief.read_text() + "- SC-2: an xlsx file reads — tested by: `true`\n")
    capsys.readouterr()
    loom.main(["trace", "--json"])
    loose = {(e["kind"], e["id"]) for e in json.loads(capsys.readouterr().out)["loose_ends"]}
    assert ("sc-without-req", "SC-2") in loose
    assert ("sc-without-req", "SC-1") not in loose  # REQ-IO-01 names it
