"""Work-packages checks bead order and creates on the owner's word."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import SCRIPT, loom


def _loose(capsys: pytest.CaptureFixture[str]) -> set[tuple[str, str]]:
    capsys.readouterr()
    loom.main(["trace", "--json"])
    return {(e["kind"], e["id"]) for e in json.loads(capsys.readouterr().out)["loose_ends"]}


def _rewrite_beads(repo: Path, edit: dict[str, dict]) -> None:
    path = repo / "loom" / "work" / "beads.jsonl"
    beads = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for bead in beads:
        bead.update(edit.get(bead["id"], {}))
    path.write_text("".join(json.dumps(b) + "\n" for b in beads))


def test_bead_order_vs_depends_on_reported(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # REQ-IO-02 depends on REQ-IO-01, but tl-two is not blocked by tl-b1n.1.
    assert ("bead-order-vs-depends-on", "tl-two") in _loose(capsys)


def test_bead_order_vs_depends_on_quiet_when_ordered(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dep = {"issue_id": "tl-two", "depends_on_id": "tl-b1n.1", "type": "blocks"}
    _rewrite_beads(repo, {"tl-two": {"dependencies": [dep]}})
    assert not {k for k in _loose(capsys) if k[0] == "bead-order-vs-depends-on"}


def test_bead_order_vs_depends_on_skips_closed_beads(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _rewrite_beads(repo, {"tl-two": {"status": "closed"}})
    assert ("bead-order-vs-depends-on", "tl-two") not in _loose(capsys)


def test_bead_order_vs_depends_on_skill_creates_on_go() -> None:
    text = (SCRIPT.parent.parent / "skills" / "work-packages" / "SKILL.md").read_text()
    assert "create now" in text and "go" in text
    assert "bead_types" in text and "`task`" in text
    assert "bead-order-vs-depends-on" in text
