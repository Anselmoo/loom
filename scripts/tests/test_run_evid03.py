"""loom-4, REQ-EVID-03: `L status` prints the drift line and the metric lines.

Drift counts product files (watched, outside the loom root and outside the test folders) changed
since the claim's base: the record's [before] sha for a claimed bead, else the merge-base with
main. The metric lines are the claimed bead's `lines` line and the `run` line; without a claim
only the `run` line.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from conftest import FAILING_TEST, git, loom


@pytest.fixture
def watched(repo: Path) -> Path:
    """The fixture repo watching scripts/ and src/, with that setting committed before any claim."""
    (repo / ".loom.toml").write_text('root = "loom"\nwatch = "src/,scripts/"\n')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: watch scripts")
    return repo


def status_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    capsys.readouterr()
    assert loom.main(["status"]) == 0
    return capsys.readouterr().out.splitlines()


def drift_of(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("drift:")]


def change_product_and_test_file(repo: Path) -> None:
    (repo / "scripts").mkdir(exist_ok=True)
    (repo / "scripts" / "feature.py").write_text("VALUE = 1\nOTHER = 2\n")
    (repo / "scripts" / "tests").mkdir(exist_ok=True)
    (repo / "scripts" / "tests" / "test_feature.py").write_text("def test_f():\n    pass\n")


def open_and_claim(repo: Path) -> None:
    """A claim in bead mode with an evidence record: `open` writes the record, `claim` the claim."""
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    assert loom.main(["claim", "tl-b1n.1"]) == 0


def before_sha(repo: Path) -> str:
    record = repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml"
    return tomllib.loads(record.read_text())["before"]["sha"]


def test_status_with_a_claim_prints_drift_since_the_before_sha_and_the_lines_line(
    watched: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    open_and_claim(watched)
    change_product_and_test_file(watched)
    lines = status_lines(capsys)
    assert drift_of(lines) == [f"drift: 1 product files changed since {before_sha(watched)[:8]}"]
    assert any(line.startswith("lines ") and "code 2" in line and "tests 2" in line for line in lines)
    assert any(line.startswith("run ") for line in lines)


def test_status_drift_and_metric_lines_follow_the_progress_and_streams_lines(
    watched: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    open_and_claim(watched)
    change_product_and_test_file(watched)
    lines = status_lines(capsys)
    drift_at = lines.index(drift_of(lines)[0])
    assert lines[0].startswith("progress ")
    assert all(line.startswith(("progress ", "streams ")) for line in lines[:drift_at])
    assert lines[drift_at + 1].startswith("lines ")
    assert lines[drift_at + 2].startswith("run ")


def test_status_without_a_claim_prints_drift_against_the_merge_base_and_the_run_line_only(
    watched: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = git(watched, "merge-base", "HEAD", "main").strip()
    change_product_and_test_file(watched)
    lines = status_lines(capsys)
    assert drift_of(lines) == [f"drift: 1 product files changed since {base[:8]}"]
    assert any(line.startswith("run ") for line in lines)
    assert not any(line.startswith("lines ") for line in lines)


def test_status_with_nothing_changed_prints_drift_none(watched: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert drift_of(status_lines(capsys)) == ["drift: none"]
    open_and_claim(watched)
    assert drift_of(status_lines(capsys)) == ["drift: none"]


def test_status_counts_only_product_files_not_tests_or_unwatched_files(
    watched: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (watched / "scripts" / "tests").mkdir(parents=True)
    (watched / "scripts" / "tests" / "test_feature.py").write_text("def test_f():\n    pass\n")
    (watched / "docs" / "x.md").write_text("changed\n")
    assert drift_of(status_lines(capsys)) == ["drift: none"]
