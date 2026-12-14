"""A verdict judges one close, not one bead.

`L verdict` stores `after_at` (the `[after] at` of the close it judged). A second verdict on
the same close exits 2; a verdict on a later close moves the old `[verdict]` to `[[verdicts]]`
(history, never overwritten). Seal refuses a BLOCKING verdict on the current close and a
verdict that judged an earlier close; a record without any verdict seals as before.

Decision table for seal (fingerprint already matching):

| [verdict] present | judged the current close | value    | seal                            |
|-------------------|--------------------------|----------|---------------------------------|
| no                | -                        | -        | ok                              |
| yes               | yes                      | PASS     | ok                              |
| yes               | yes                      | CONCERNS | ok                              |
| yes               | yes                      | BLOCKING | refused: fix and close again    |
| yes               | no                       | any      | refused: verifier on this close |

`after.at` has one-second resolution, so the tests give evidence a clock that ticks once per
call; real closes are minutes apart.
"""

from __future__ import annotations

import datetime as dt
import itertools
import tomllib
from pathlib import Path

import pytest
from conftest import FAILING_TEST, git, loom

from loomlib import evidence

BEAD = "tl-b1n.1"
RECORD = Path("loom") / "evidence" / BEAD / "record.toml"


@pytest.fixture(autouse=True)
def ticking_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every evidence timestamp is one second after the previous one."""
    start = dt.datetime(2026, 12, 14, 9, 0, 0, tzinfo=dt.UTC)
    ticks = (start + dt.timedelta(seconds=n) for n in itertools.count())
    monkeypatch.setattr(evidence, "now", lambda: next(ticks).strftime("%Y-%m-%dT%H:%M:%SZ"))


def record(repo: Path) -> dict:
    return tomllib.loads((repo / RECORD).read_text())


def verdict(tmp_path: Path, value: str) -> int:
    report = tmp_path / f"{value}.md"
    report.write_text(f"{value}: report\n")
    return loom.main(["verdict", BEAD, value, "--report", str(report)])


def built(repo: Path) -> None:
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "src/feature.txt")
    git(repo, "commit", "-qm", "feat: feature")


def claimed_and_closed(repo: Path) -> None:
    assert loom.main(["claim", BEAD]) == 0
    built(repo)
    assert loom.main(["close", BEAD]) == 0


def test_blocking_park_resume_close_concerns_then_seal(repo: Path, tmp_path: Path) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "BLOCKING") == 0
    first_at = record(repo)["after"]["at"]
    assert record(repo)["verdict"]["after_at"] == first_at
    assert loom.main(["park", BEAD, "--reason", "owner decides"]) == 0
    assert loom.main(["claim", BEAD]) == 0
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, "CONCERNS") == 0
    assert loom.main(["seal", BEAD]) == 0
    rec = record(repo)
    assert rec["verdict"]["value"] == "CONCERNS" and rec["verdict"]["after_at"] == rec["after"]["at"]
    assert [(v["value"], v["after_at"]) for v in rec["verdicts"]] == [("BLOCKING", first_at)]


def test_resumed_close_without_a_new_verdict_is_not_sealed(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "BLOCKING") == 0
    assert loom.main(["park", BEAD, "--reason", "owner decides"]) == 0
    assert loom.main(["claim", BEAD]) == 0
    assert loom.main(["close", BEAD]) == 0
    capsys.readouterr()
    assert loom.main(["seal", BEAD]) == 1
    assert "the last verdict judged an earlier close; run the verifier on this close first" in capsys.readouterr().err
    assert "sealed_at" not in record(repo)["after"]


def test_blocking_then_second_close_then_pass_seals(repo: Path, tmp_path: Path) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "BLOCKING") == 0
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, "PASS") == 0
    assert loom.main(["seal", BEAD]) == 0
    assert [v["value"] for v in record(repo)["verdicts"]] == ["BLOCKING"]


def test_three_closes_keep_the_first_two_verdicts_in_order(repo: Path, tmp_path: Path) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "BLOCKING") == 0
    first_at = record(repo)["after"]["at"]
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, "CONCERNS") == 0
    second_at = record(repo)["after"]["at"]
    assert loom.main(["park", BEAD, "--reason", "owner decides"]) == 0
    assert loom.main(["claim", BEAD]) == 0
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, "PASS") == 0
    rec = record(repo)
    assert [(v["value"], v["after_at"]) for v in rec["verdicts"]] == [("BLOCKING", first_at), ("CONCERNS", second_at)]
    assert rec["verdict"]["value"] == "PASS"


def test_second_verdict_on_the_same_close_exits_2(repo: Path, tmp_path: Path) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "PASS") == 0
    before = (repo / RECORD).read_bytes()
    assert verdict(tmp_path, "CONCERNS") == 2
    assert (repo / RECORD).read_bytes() == before


def test_record_without_a_verdict_seals(repo: Path) -> None:
    claimed_and_closed(repo)
    assert loom.main(["seal", BEAD]) == 0


def test_blocking_verdict_on_the_current_close_is_not_sealed(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "BLOCKING") == 0
    capsys.readouterr()
    assert loom.main(["seal", BEAD]) == 1
    assert "verdict BLOCKING; fix and close again, or park" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["PASS", "CONCERNS"])
def test_non_blocking_verdict_on_the_current_close_seals(repo: Path, tmp_path: Path, value: str) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, value) == 0
    assert loom.main(["seal", BEAD]) == 0


def legacy_verdict(repo: Path, at: str, value: str = "BLOCKING") -> None:
    """A verdict written before `after_at` existed: value, sha and at only."""
    text = (repo / RECORD).read_text()
    (repo / RECORD).write_text(text + f'\n[verdict]\nvalue = "{value}"\nsha = "abc"\nat = "{at}"\n')


@pytest.mark.parametrize(
    ("offset", "second_verdict", "seal"),
    [(0, 2, 1), (1, 2, 1), (-1, 0, 0)],
    ids=["legacy-at-equals-after", "legacy-after-the-close", "legacy-before-the-close"],
)
def test_legacy_verdict_counts_for_the_close_it_follows(
    repo: Path, tmp_path: Path, offset: int, second_verdict: int, seal: int
) -> None:
    """A verdict without after_at judged the current close when verdict.at >= after.at."""
    assert loom.main(["open", BEAD, "--run", FAILING_TEST]) == 0
    built(repo)
    assert loom.main(["close", BEAD]) == 0
    after = dt.datetime.fromisoformat(record(repo)["after"]["at"].replace("Z", "+00:00"))
    legacy_verdict(repo, (after + dt.timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    if seal == 1:
        assert loom.main(["seal", BEAD]) == 1
    assert verdict(tmp_path, "PASS") == second_verdict
    assert loom.main(["seal", BEAD]) == seal


def check_require_verdict(repo: Path) -> int:
    """Commit the evidence, as the close flow does, then run the CI gate with --require-verdict."""
    git(repo, "add", "loom")  # the evidence only; the verifier reports lie loose in the toy repo
    git(repo, "commit", "-qm", "docs: evidence")
    return loom.main(["check", "--base", "main", "--bead", BEAD, "--require-verdict"])


def test_check_refuses_a_pass_that_judged_an_earlier_close(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "PASS") == 0
    assert loom.main(["close", BEAD]) == 0
    capsys.readouterr()
    assert check_require_verdict(repo) == 1
    assert "verdict judged an earlier close; PASS on this close required" in capsys.readouterr().out


def test_check_accepts_a_pass_on_the_second_close(repo: Path, tmp_path: Path) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, "PASS") == 0
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, "PASS") == 0
    assert check_require_verdict(repo) == 0


@pytest.mark.parametrize(("offset", "code"), [(0, 0), (1, 0), (-1, 1)], ids=["at-equals", "after", "before"])
def test_check_reads_a_legacy_pass_as_before(repo: Path, offset: int, code: int) -> None:
    """A legacy PASS without after_at counts for the close it follows (verdict.at >= after.at)."""
    assert loom.main(["open", BEAD, "--run", FAILING_TEST]) == 0
    built(repo)
    assert loom.main(["close", BEAD]) == 0
    after = dt.datetime.fromisoformat(record(repo)["after"]["at"].replace("Z", "+00:00"))
    legacy_verdict(repo, (after + dt.timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ"), "PASS")
    assert check_require_verdict(repo) == code


@pytest.mark.parametrize("value", ["CONCERNS", "BLOCKING"])
def test_check_still_requires_pass_on_the_current_close(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    claimed_and_closed(repo)
    assert verdict(tmp_path, value) == 0
    capsys.readouterr()
    assert check_require_verdict(repo) == 1
    assert f"verdict is {value}, PASS required" in capsys.readouterr().out


CAP_MESSAGE = (
    f"loom: {BEAD} has two BLOCKING verdicts; the owner decides: park it with --owner, "
    "or the owner records an override for this branch (loom.py override --branch slice/tl-b1n.1 ...)"
)


def round_with(repo: Path, tmp_path: Path, value: str) -> None:
    """Close the resumed or fresh claim, record `value`, park and claim again."""
    assert loom.main(["close", BEAD]) == 0
    assert verdict(tmp_path, value) == 0
    assert loom.main(["park", BEAD, "--reason", "next round"]) == 0
    assert loom.main(["claim", BEAD]) == 0


def two_blocking_rounds(repo: Path, tmp_path: Path) -> None:
    assert loom.main(["claim", BEAD]) == 0
    built(repo)
    round_with(repo, tmp_path, "BLOCKING")
    round_with(repo, tmp_path, "BLOCKING")


def test_two_blocking_verdicts_refuse_a_further_close(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    two_blocking_rounds(repo, tmp_path)
    before = (repo / RECORD).read_bytes()
    capsys.readouterr()
    assert loom.main(["close", BEAD]) == 2
    assert CAP_MESSAGE in capsys.readouterr().err
    assert (repo / RECORD).read_bytes() == before


def test_a_branch_override_lets_the_close_run_and_is_recorded(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    two_blocking_rounds(repo, tmp_path)
    args = ["override", "--who", "owner", "--why", "one more round", "--hours", "1", "--branch", "slice/tl-b1n.1"]
    assert loom.main(args) == 0
    capsys.readouterr()
    assert loom.main(["close", BEAD]) == 0
    out = capsys.readouterr().out
    allowed = record(repo)["close"]["override"]
    assert allowed.startswith("branch slice/tl-b1n.1 — owner: one more round (until ")
    assert f"loom: {BEAD}: two BLOCKING verdicts, allowed by {allowed}" in out
    assert verdict(tmp_path, "PASS") == 0


def test_a_paths_only_override_does_not_lift_the_cap(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    two_blocking_rounds(repo, tmp_path)
    assert loom.main(["override", "--who", "owner", "--why", "x", "--hours", "1", "--paths", "src/"]) == 0
    capsys.readouterr()
    assert loom.main(["close", BEAD]) == 2
    assert CAP_MESSAGE in capsys.readouterr().err


def test_one_blocking_then_pass_has_no_cap(repo: Path, tmp_path: Path) -> None:
    assert loom.main(["claim", BEAD]) == 0
    built(repo)
    round_with(repo, tmp_path, "BLOCKING")
    round_with(repo, tmp_path, "PASS")
    assert loom.main(["close", BEAD]) == 0
    assert "override" not in record(repo)["close"]


def test_a_verdict_after_two_blocking_is_refused(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    two_blocking_rounds(repo, tmp_path)
    assert loom.main(["override", "--who", "owner", "--why", "x", "--hours", "1", "--branch", "slice/*"]) == 0
    assert loom.main(["close", BEAD]) == 0
    (repo / "loom" / "overrides.toml").unlink()
    capsys.readouterr()
    assert verdict(tmp_path, "PASS") == 2
    assert CAP_MESSAGE in capsys.readouterr().err
    assert record(repo)["verdict"]["value"] == "BLOCKING"
