"""One decision-critic per cluster, objections kept in a report."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import SCRIPT, loom

PLUGIN = SCRIPT.parent.parent


def test_decide_critic_report_clusters_by_parent_and_question(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    decisions = repo / "loom" / "decisions"
    for d_id, answers, parents in (
        ("D-002", "Q-02", "D-001"),
        ("D-003", "Q-03", "D-002"),
        ("D-004", "Q-04", "—"),
        ("D-005", "Q-04", "—"),
    ):
        (decisions / f"{d_id}.md").write_text(
            f"## {d_id} — 2026-12-12\n- decision: x\n- answers: {answers}\n- parents: {parents}\n- mode: provisional\n"
        )
    capsys.readouterr()
    assert loom.main(["clusters", "D-002", "D-003", "D-004", "D-005"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == ["cluster 1: D-002 D-003", "cluster 2: D-004 D-005"]  # a parent chain; the same question


def test_decide_critic_report_named_by_the_command_and_template() -> None:
    """no critic report file; objections go into the reviewed D-entry as `- review:` lines.

    The critic runs only on one-way doors, once per cluster that `L clusters` prints.
    """
    command = (PLUGIN / "commands" / "loom-decide.md").read_text()
    assert "once per cluster" in command and "L clusters" in command and "one-way" in command
    assert "- review: <objection> -> <accepted|rejected|open>" in command
    template = (PLUGIN / "assets" / "templates" / "decision.md").read_text()
    assert "- review: <objection> -> <accepted|rejected|open>" in template
    for text in (command, template, (PLUGIN / "references" / "decide.md").read_text()):
        assert "reports/critic-" not in text
