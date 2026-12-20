"""loom-15, REQ-FRONT-01, D-012: `L status` prints the budget of the claimed bead's weight class.

The line reads `budget: <elapsed> of <limit> (<class>)`, elapsed counted from the claim's `at`
time, and ends in ` · over` once elapsed is past the limit. The class comes from the bead: type
`chore` is trivial (30 min), a bead whose requirement cites a decision with `door: one-way` is a
one-way door (4 h), every other bead is normal (2 h). `.loom.toml` `[metrics] budget_trivial`,
`budget_normal` and `budget_oneway` (minutes) replace the limits. A spike claim or no claim
prints no budget line. The line follows the drift line and sits above the `settings:` line; the
metric lines stay directly after the drift line. The front door text names each budget on the
line of its weight class.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from conftest import FAILING_TEST, SCRIPT, git, loom

ROOT = SCRIPT.parent.parent
COMMAND = ROOT / "commands" / "loom.md"
FRONT_DOOR = ROOT / "references" / "front-door.md"
CHORE = "tl-doc"
FEATURE = "tl-b1n.1"
AT_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
HALF_MINUTE = 30


def status_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    capsys.readouterr()
    assert loom.main(["status"]) == 0
    return capsys.readouterr().out.splitlines()


def budget_of(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("budget:")]


def claim(bead: str) -> None:
    assert loom.main(["claim", bead, "--run", FAILING_TEST]) == 0


def age_claim(repo: Path, seconds: int) -> None:
    """Rewrite the claim as if it had been written `seconds` ago, through the claim writer."""
    from loomlib.claims import current_claim, write_claim

    root = repo / "loom"
    old = current_claim(repo, root)
    assert old is not None
    at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=seconds)
    write_claim(repo, root, {**old, "at": at.strftime(AT_FORMAT)})


def commit_file(repo: Path, name: str, text: str) -> None:
    (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", f"chore: {name}")


def make_one_way(repo: Path) -> None:
    """The feature's requirement cites decision D-001, and D-001 is a one-way door."""
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(reqs.read_text().replace("- source: SC-1, Q-01\n", "- source: SC-1, Q-01, D-001\n"))
    decision = repo / "loom" / "decisions" / "D-001.md"
    decision.write_text(decision.read_text().replace("- door: two-way", "- door: one-way"))
    # The test owner confirms the amended decision before a dependent bead can be claimed.
    assert loom.main(["decision-question", "D-001"]) == 0  # #18: confirm checks the shown question
    assert loom.main(["decision-confirm", "D-001", "--by", "t"]) == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: one-way door")


def test_normal_bead_has_two_hour_budget_right_after_the_claim(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 2h (normal)"]


def test_chore_bead_has_thirty_minute_budget(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(CHORE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 30m (trivial)"]


def test_bead_whose_requirement_cites_a_one_way_decision_has_four_hour_budget(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_one_way(repo)
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 4h (one-way door)"]


def test_two_way_decision_keeps_the_bead_normal(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(reqs.read_text().replace("- source: SC-1, Q-01\n", "- source: SC-1, Q-01, D-001\n"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: cite a two-way decision")
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 2h (normal)"]


def test_chore_stays_trivial_even_when_its_requirement_cites_a_one_way_decision(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_one_way(repo)
    claim(CHORE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 30m (trivial)"]


def test_elapsed_time_counts_from_the_claim(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(FEATURE)
    age_claim(repo, 72 * 60 + HALF_MINUTE)
    assert budget_of(status_lines(capsys)) == ["budget: 1h12m of 2h (normal)"]


def test_elapsed_under_an_hour_shows_minutes_only(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(FEATURE)
    age_claim(repo, 45 * 60 + HALF_MINUTE)
    assert budget_of(status_lines(capsys)) == ["budget: 45m of 2h (normal)"]


@pytest.mark.parametrize(
    ("bead", "limit_minutes", "limit_text"),
    [(CHORE, 30, "30m"), (FEATURE, 120, "2h")],
)
def test_over_shows_only_past_the_limit(
    repo: Path, capsys: pytest.CaptureFixture[str], bead: str, limit_minutes: int, limit_text: str
) -> None:
    claim(bead)
    age_claim(repo, limit_minutes * 60 - 90)
    assert not budget_of(status_lines(capsys))[0].endswith("· over")
    age_claim(repo, limit_minutes * 60 + 90)
    line = budget_of(status_lines(capsys))[0]
    assert line.endswith(f" of {limit_text} ({'trivial' if bead == CHORE else 'normal'}) · over")


def test_over_line_has_the_exact_text(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(CHORE)
    age_claim(repo, 31 * 60 + HALF_MINUTE)
    assert budget_of(status_lines(capsys)) == ["budget: 31m of 30m (trivial) · over"]


def test_config_overrides_the_limit_of_each_class(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commit_file(repo, ".loom.toml", "[metrics]\nbudget_trivial = 10\nbudget_normal = 90\nbudget_oneway = 300\n")
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 1h30m (normal)"]
    assert loom.main(["release", FEATURE]) == 0
    claim(CHORE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 10m (trivial)"]


def test_config_override_of_the_one_way_limit(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_one_way(repo)
    commit_file(repo, ".loom.toml", "[metrics]\nbudget_oneway = 300\n")
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 5h (one-way door)"]


def test_over_follows_the_configured_limit(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commit_file(repo, ".loom.toml", "[metrics]\nbudget_normal = 90\n")
    claim(FEATURE)
    age_claim(repo, 100 * 60)
    assert budget_of(status_lines(capsys)) == ["budget: 1h40m of 1h30m (normal) · over"]


def test_metrics_table_without_budget_keys_keeps_the_defaults(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commit_file(repo, ".loom.toml", '[metrics]\ncode = ["src/"]\n')
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 2h (normal)"]


@pytest.mark.parametrize("value", ["0", "-5", '"soon"', "1.5", "true"])
def test_unusable_config_value_falls_back_to_the_default(
    repo: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    commit_file(repo, ".loom.toml", f"[metrics]\nbudget_normal = {value}\n")
    claim(FEATURE)
    assert budget_of(status_lines(capsys)) == ["budget: 0m of 2h (normal)"]


def test_no_claim_prints_no_budget_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert budget_of(status_lines(capsys)) == []


def test_spike_claim_prints_no_budget_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["claim", FEATURE, "--spike"]) == 0
    age_claim(repo, 10 * 3600)
    assert budget_of(status_lines(capsys)) == []


def test_released_claim_prints_no_budget_line(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(FEATURE)
    assert loom.main(["release", FEATURE]) == 0
    assert budget_of(status_lines(capsys)) == []


def test_budget_line_sits_after_the_drift_line_and_above_settings(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claim(FEATURE)
    lines = status_lines(capsys)
    drift_at = next(i for i, line in enumerate(lines) if line.startswith("drift:"))
    budget_at = next(i for i, line in enumerate(lines) if line.startswith("budget:"))
    settings_at = next(i for i, line in enumerate(lines) if line.startswith("settings:"))
    assert drift_at < budget_at < settings_at
    assert len(budget_of(lines)) == 1


def test_status_never_fails_on_an_unreadable_claim_time(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from loomlib.claims import current_claim, write_claim

    claim(FEATURE)
    old = current_claim(repo, repo / "loom")
    assert old is not None
    write_claim(repo, repo / "loom", {**old, "at": "yesterday"})
    assert budget_of(status_lines(capsys)) == []


def test_status_prints_no_exit_code_for_an_overrun(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(CHORE)
    age_claim(repo, 5 * 3600)
    capsys.readouterr()
    assert loom.main(["status"]) == 0


def test_command_names_the_budget_on_the_line_of_each_weight_class() -> None:
    lines = COMMAND.read_text().splitlines()

    def class_line(name: str) -> str:
        found = [line for line in lines if line.startswith(f"   - {name}")]
        assert len(found) == 1, name
        return found[0]

    assert "30 min" in class_line("trivial") and "about 3 dispatches" in class_line("trivial")
    assert "2 h" in class_line("normal") and "about 10 dispatches" in class_line("normal")
    assert "4 h" in class_line("one-way door") and "about 15 dispatches" in class_line("one-way door")


def test_front_door_table_has_a_budget_column() -> None:
    rows = [line for line in FRONT_DOOR.read_text().splitlines() if line.startswith("| ")]
    assert [cell.strip() for cell in rows[0].strip("|").split("|")][-1] == "budget"
    by_class = {row.split("|")[1].strip(): row for row in rows[2:5]}
    assert by_class["trivial"].split("|")[-2].strip() == "30 min, about 3 dispatches"
    assert by_class["normal"].split("|")[-2].strip() == "2 h, about 10 dispatches"
    assert by_class["one-way door"].split("|")[-2].strip() == "4 h, about 15 dispatches"


def test_front_door_says_status_prints_the_time_budget_and_dispatches_stay_prose() -> None:
    text = FRONT_DOOR.read_text()
    assert "`L status` prints `budget:" in text
    assert "dispatch counts are prose" in text
