"""Answers modes and the provisional (agent) mode."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import SCRIPT, loom


@pytest.mark.parametrize(
    "person, repo_value, expected",
    [
        ("", "", "ask"),  # default
        ("suggest", "overnight", "suggest"),  # stricter wins
        ("overnight", "ask", "ask"),
        ("overnight", "", "overnight"),
        ("", "suggest", "suggest"),
        ("auto", "", "ask"),  # no unreviewed auto mode: an unknown value is ignored
    ],
)
def test_answers_mode_stricter_wins(
    repo: Path, monkeypatch: pytest.MonkeyPatch, person: str, repo_value: str, expected: str
) -> None:
    from loomlib.config import settings

    if person:
        monkeypatch.setenv("CLAUDE_PLUGIN_OPTION_ANSWERS", person)
    if repo_value:
        (repo / ".loom.toml").write_text(f'answers = "{repo_value}"\n')
    assert settings(repo).answers == expected


def test_answers_mode_is_shown_by_status(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    loom.main(["status"])
    assert "answers = ask (default)" in capsys.readouterr().out


def test_provisional_agent_mode_in_template_and_gate(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    template = SCRIPT.parent.parent / "assets" / "templates" / "decision.md"
    assert "provisional (agent)" in template.read_text()
    d001 = repo / "loom" / "decisions" / "D-001.md"
    d001.write_text(d001.read_text().replace("- mode: confirmed (t)", "- mode: provisional (agent)"))
    capsys.readouterr()
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0  # two-way: treated as provisional
    assert "provisional" in capsys.readouterr().out
    loom.main(["release", "tl-b1n.1"])
    d001.write_text(d001.read_text().replace("- door: two-way", "- door: one-way"))
    assert loom.main(["claim", "tl-two", "--no-bd"]) != 0  # one-way needs confirmed (REQ-IO-02 -> REQ-IO-01)
