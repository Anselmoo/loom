"""Page commands end with `open: <repo-relative path>`."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import loom
from test_pages import add_questions


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out.rstrip("\n").splitlines()[-1]


def assert_open_line(repo: Path, capsys: pytest.CaptureFixture[str], expected: str) -> None:
    line = last_line(capsys)
    assert line == f"open: {expected}"
    assert (repo / expected).is_file()


def test_trace_html_ends_with_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["trace", "--html"]) == 0
    assert_open_line(repo, capsys, "loom/reports/TRACE.html")


def test_questions_ends_with_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    add_questions(repo, 6)
    assert loom.main(["questions"]) == 0
    assert_open_line(repo, capsys, "loom/reports/QUESTIONS.html")


def test_questions_force_ends_with_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["questions", "--force"]) == 0
    assert_open_line(repo, capsys, "loom/reports/QUESTIONS.html")


def test_questions_without_page_prints_no_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["questions"]) == 0
    assert "open:" not in capsys.readouterr().out
    assert not (repo / "loom" / "reports" / "QUESTIONS.html").exists()


def test_morning_ends_with_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["morning"]) == 0
    assert_open_line(repo, capsys, "loom/reports/MORNING.html")


def test_pm_new_ends_with_open_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["pm", "new", "--trigger", "fix-on-fix", "--beads", "tl-b1n.1"]) == 0
    assert_open_line(repo, capsys, "loom/postmortems/PM-001.md")
