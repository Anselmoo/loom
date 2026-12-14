"""How `.github/scripts/release.py` finds the merged pull request and waits for tox after a push to main.

`find-pr` writes the pull request merged as the pushed commit to $GITHUB_OUTPUT, `wait-tox` releases
only after the latest `tox` check run on that commit succeeded. `gh api` is replaced by a stub.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "release.py"
_spec = importlib.util.spec_from_file_location("release_script_push", SCRIPT)
assert _spec is not None and _spec.loader is not None
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

SHA = "a" * 40
BODY = "Adds JSON output to tally.\n\n## Changelog\n\n- `tally --json` prints lines, words and bytes\n"


def pull(number: int = 7, sha: str = SHA, merged: bool = True, labels: tuple[str, ...] = ("release:minor",)) -> dict:
    """A pull request as `gh api .../commits/<sha>/pulls` lists it."""
    return {
        "number": number,
        "title": "Add JSON",
        "body": BODY,
        "merged_at": "2026-12-01T10:00:00Z" if merged else None,
        "merge_commit_sha": sha,
        "labels": [{"name": name} for name in labels],
    }


def runs(*items: tuple[str, str | None, str]) -> dict:
    """A check-runs answer from (status, conclusion, started_at) triples."""
    return {
        "total_count": len(items),
        "check_runs": [{"status": s, "conclusion": c, "started_at": t} for s, c, t in items],
    }


def parse_output(text: str) -> dict[str, str]:
    """Read $GITHUB_OUTPUT the way the runner does: key=value and key<<DELIM ... DELIM."""
    values: dict[str, str] = {}
    lines = iter(text.splitlines())
    for line in lines:
        if "<<" in line and ("=" not in line or line.index("<<") < line.index("=")):
            key, delim = line.split("<<", 1)
            chunk = []
            for inner in lines:
                if inner == delim:
                    break
                chunk.append(inner)
            values[key] = "\n".join(chunk)
        else:
            key, value = line.split("=", 1)
            values[key] = value
    return values


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The Actions environment of a push to main, with a $GITHUB_OUTPUT that already has a line."""
    out = tmp_path / "output"
    out.write_text("earlier=1\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("GITHUB_REPOSITORY", "tally/tally")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    return out


def test_pr_from_picks_the_pull_request_merged_as_the_sha() -> None:
    other, ours = pull(number=6, sha="b" * 40), pull(number=7)
    assert release.pr_from([other, ours], SHA) is ours


def test_pr_from_ignores_an_unmerged_pull_request_with_the_same_sha() -> None:
    assert release.pr_from([pull(merged=False)], SHA) is None


def test_pr_from_without_pull_requests_is_none() -> None:
    assert release.pr_from([], SHA) is None


def test_pr_from_with_another_sha_is_none() -> None:
    assert release.pr_from([pull(sha="b" * 40)], SHA) is None


@pytest.mark.parametrize(
    ("check_runs", "state"),
    [
        (runs(), "missing"),
        ({}, "missing"),
        (runs(("queued", None, "")), "wait"),
        (runs(("in_progress", None, "2026-12-01T10:00:00Z")), "wait"),
        (runs(("completed", "success", "2026-12-01T10:00:00Z")), "success"),
        (runs(("completed", "failure", "2026-12-01T10:00:00Z")), "failure"),
        (runs(("completed", "cancelled", "2026-12-01T10:00:00Z")), "cancelled"),
        (runs(("completed", None, "2026-12-01T10:00:00Z")), "missing"),
    ],
)
def test_tox_state(check_runs: dict, state: str) -> None:
    assert release.tox_state(check_runs) == state


def test_tox_state_takes_the_latest_run() -> None:
    old_red_new_green = runs(
        ("completed", "failure", "2026-12-01T10:00:00Z"),
        ("completed", "success", "2026-12-01T11:00:00Z"),
    )
    old_green_new_running = runs(
        ("completed", "success", "2026-12-01T10:00:00Z"),
        ("in_progress", None, "2026-12-01T11:00:00Z"),
    )
    assert release.tox_state(old_red_new_green) == "success"
    assert release.tox_state(old_green_new_running) == "wait"
    assert release.tox_state(runs(("completed", "success", "t1"), ("queued", None, ""))) == "wait"


def test_star_bullets_and_a_lower_case_heading_count() -> None:
    body = "## changelog\n* `tally -l` counts lines only\n* `tally -w` counts words only\n"
    assert (
        release.notes_from("7", "Add flags", body) == "* `tally -l` counts lines only\n* `tally -w` counts words only"
    )


def test_indented_line_after_a_blank_line_ends_the_item() -> None:
    body = "## Changelog\n- `tally` counts bytes\n\n  a loose indented note\n"
    assert release.notes_from("7", "Bytes", body) == "- `tally` counts bytes"


def test_indented_sub_bullet_after_a_blank_line_stays_in_the_item() -> None:
    body = "## Changelog\n- `tally` counts bytes\n\n  - also for stdin\n"
    assert release.notes_from("7", "Bytes", body) == "- `tally` counts bytes\n  - also for stdin"


def test_empty_body_gives_the_title_bullet() -> None:
    assert release.notes_from("7", "Add JSON", "") == "- Add JSON (#7)"


def test_outputs_for_a_release_pull_request() -> None:
    values = parse_output(release.outputs_for(pull(labels=("docs", "release:minor")), "EOF_x"))
    assert values == {
        "number": "7",
        "title": "Add JSON",
        "labels": json.dumps(["docs", "release:minor"]),
        "part": "minor",
        "body": BODY,
    }


def test_outputs_for_keeps_the_body_verbatim() -> None:
    text = release.outputs_for(pull(), "EOF_x")
    assert f"body<<EOF_x\n{BODY}\nEOF_x\n" in text


def test_outputs_without_a_release_label_leave_part_empty() -> None:
    assert parse_output(release.outputs_for(pull(labels=("docs",)), "EOF_x"))["part"] == ""


def test_outputs_without_a_pull_request_leave_part_empty() -> None:
    assert release.outputs_for(None, "EOF_x") == "part=\n"


def test_outputs_refuse_a_delimiter_inside_the_body() -> None:
    pr = pull() | {"body": "- `tally` prints EOF_x\n"}
    with pytest.raises(ValueError):
        release.outputs_for(pr, "EOF_x")


def test_outputs_with_a_missing_body() -> None:
    assert "body<<EOF_x\n\nEOF_x\n" in release.outputs_for(pull() | {"body": None}, "EOF_x")


def test_find_pr_appends_the_pull_request(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    monkeypatch.setattr(release, "gh_api", lambda path: asked.append(path) or [pull()])
    assert release.main(["find-pr"]) == 0
    assert asked == [f"repos/tally/tally/commits/{SHA}/pulls"]
    text = env.read_text(encoding="utf-8")
    assert text.startswith("earlier=1\n")
    values = parse_output(text)
    assert (values["number"], values["part"], values["title"]) == ("7", "minor", "Add JSON")
    assert values["body"].startswith("Adds JSON output to tally.")


def test_find_pr_without_a_merged_pull_request(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(release, "gh_api", lambda path: [pull(merged=False)])
    assert release.main(["find-pr"]) == 0
    assert env.read_text(encoding="utf-8") == "earlier=1\npart=\n"
    assert capsys.readouterr().out == (
        f"release: no merged pull request with a release:* label for {SHA}; nothing to release\n"
    )


def test_find_pr_without_a_release_label(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(release, "gh_api", lambda path: [pull(labels=("docs",))])
    assert release.main(["find-pr"]) == 0
    assert parse_output(env.read_text(encoding="utf-8"))["part"] == ""
    assert "nothing to release" in capsys.readouterr().out


def test_find_pr_uses_a_random_delimiter(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release, "gh_api", lambda path: [pull()])
    release.main(["find-pr"])
    release.main(["find-pr"])
    delims = [line.split("<<", 1)[1] for line in env.read_text(encoding="utf-8").splitlines() if "<<" in line]
    assert len(delims) == 2 and delims[0] != delims[1]


def stub_polls(monkeypatch: pytest.MonkeyPatch, answers: list[dict]) -> list[str]:
    """Answer `gh api` from `answers`, skip the sleeps, and return the paths asked for."""
    asked: list[str] = []
    feed = iter(answers)
    monkeypatch.setattr(release, "gh_api", lambda path: asked.append(path) or next(feed))
    monkeypatch.setattr(release.time, "sleep", lambda seconds: None)
    return asked


def test_wait_tox_succeeds_after_waiting(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = [runs(), runs(("in_progress", None, "t1")), runs(("completed", "success", "t1"))]
    asked = stub_polls(monkeypatch, answers)
    assert release.main(["wait-tox"]) == 0
    assert asked == [f"repos/tally/tally/commits/{SHA}/check-runs?check_name=tox&filter=latest"] * 3
    assert "::error::" not in capsys.readouterr().out


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out", "skipped", "neutral"])
def test_wait_tox_stops_on_any_other_conclusion(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], conclusion: str
) -> None:
    asked = stub_polls(monkeypatch, [runs(("completed", conclusion, "t1"))] * 5)
    assert release.main(["wait-tox"]) == 1
    assert len(asked) == 1
    assert capsys.readouterr().out == f"::error::not releasing: tox on {SHA} is '{conclusion}'\n"


def test_wait_tox_times_out_without_a_run(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = stub_polls(monkeypatch, [runs()] * release.TOX_POLLS)
    assert release.main(["wait-tox"]) == 1
    assert len(asked) == release.TOX_POLLS == 40
    assert capsys.readouterr().out == f"::error::not releasing: tox on {SHA} is 'missing'\n"


def test_wait_tox_times_out_while_running(
    env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stub_polls(monkeypatch, [runs(("in_progress", None, "t1"))] * 3)
    assert release.wait_tox(polls=3, seconds=0) == 1
    assert capsys.readouterr().out == f"::error::not releasing: tox on {SHA} is 'still running'\n"


def test_wait_tox_sleeps_between_polls_only(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    feed = iter([runs(), runs(), runs(("completed", "success", "t1"))])
    monkeypatch.setattr(release, "gh_api", lambda path: next(feed))
    monkeypatch.setattr(release.time, "sleep", slept.append)
    assert release.wait_tox() == 0
    assert slept == [release.TOX_POLL_SECONDS] * 2 and release.TOX_POLL_SECONDS == 30


def test_dry_run_reads_the_environment(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("LABELS", json.dumps(["release:patch"]))
    monkeypatch.setenv("PR_NUMBER", "7")
    monkeypatch.setenv("PR_TITLE", "Add JSON")
    monkeypatch.setenv("PR_BODY", BODY)
    assert release.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "(patch, #7)" in out and out.endswith("- `tally --json` prints lines, words and bytes\n")


def test_no_release_label_does_nothing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("LABELS", "[]")
    assert release.main([]) == 0
    assert capsys.readouterr().out == "release: no release:* label; nothing to do\n"
