"""run metrics computed by Python from git and the loom records."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

from loomlib import metrics, metrics_page

CATS = metrics.DEFAULTS
CLAIM = dt.datetime(2026, 12, 13, 10, 0, tzinfo=dt.UTC)


def test_split_numstat_every_category_binary_and_other() -> None:
    sample = "\n".join(
        [
            "10\t2\tscripts/loomlib/metrics.py",
            "7\t0\tscripts/tests/test_metrics.py",
            "4\t1\tskills/work-on-bead/SKILL.md",
            "3\t0\tloom/requirements/metrics.md",
            "-\t-\tassets/art/loom.png",
            "5\t0\tREADME.md",
            "2\t0\tscripts/{old.py => loomlib/new.py}",
        ]
    )
    assert metrics.split_numstat(sample, CATS) == {
        "code": 12,
        "tests": 7,
        "prose": 4,
        "records": 3,
        "other": 5,
    }


def test_split_numstat_tests_prefix_beats_code() -> None:
    assert metrics.category_of("scripts/tests/x.py", CATS) == "tests"
    assert metrics.split_numstat("9\t0\tscripts/tests/x.py", CATS)["tests"] == 9


def test_lead_in_progress_and_not_started() -> None:
    assert metrics.lead(CLAIM, None, dirty_product=True) == "in progress"
    assert metrics.lead(CLAIM, None, dirty_product=False) == "not started"
    assert metrics.lead(CLAIM, CLAIM + dt.timedelta(minutes=6, seconds=30), dirty_product=False) == 6


def test_off_scope_without_paths_is_na() -> None:
    assert metrics.off_scope(["src/a.py"], None, "loom/") == "n/a"
    assert metrics.off_scope(["src/a.py", "docs/x.md", "loom/BRIEF.md"], ["src/"], "loom/") == ["docs/x.md"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def test_status_lines_end_to_end_in_a_tmp_repo(tmp_path: Path) -> None:
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.org")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / ".loom.toml").write_text('root = "loom"\n\n[metrics]\ncode = ["src/"]\ntests = ["src/tests/"]\n')
    (repo / "src" / "tests").mkdir(parents=True)
    (repo / "src" / "base.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    claim_sha = git(repo, "rev-parse", "HEAD").strip()

    evidence = repo / "loom" / "evidence" / "t-1"
    evidence.mkdir(parents=True)
    evidence.joinpath("record.toml").write_text(
        f'schema = "evidence/2"\nbead = "t-1"\n\n[before]\nsha = "{claim_sha}"\nexit = 1\nat = "2026-12-13T10:00:00Z"\n'
    )
    (repo / "loom" / "work").mkdir()
    (repo / "loom" / "work" / "store.jsonl").write_text(json.dumps({"id": "t-1", "paths": ["src/"]}) + "\n")
    (repo / "src" / "feature.py").write_text("a = 1\nb = 2\nc = 3\nd = 4\n")
    (repo / "src" / "tests" / "test_feature.py").write_text("def test_a():\n    pass\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "commit", "-qm", "feat", "--date", "2026-12-13T10:06:00Z")
    (repo / "docs.md").write_text("off scope\n")  # uncommitted, unrelated: outside the bead, counted nowhere

    root = repo / "loom"
    data = metrics.record_for_close(repo, root, "t-1")
    assert data["lines"]["code"] == 4 and data["lines"]["tests"] == 2
    assert data["pace"]["off_scope"] == []
    lines = metrics.status_lines(repo, root, "t-1")
    assert lines[0] == "lines  code 4 · tests 2 · prose 0 · records 8 (records 57.1 %)"
    assert lines[1].startswith("run    code 4 · tests 2")
    assert lines[2] == "pace   lead 6 min · commits 1 · closes 0 · off-scope 0 · test:code 0.50"
    assert metrics.status_lines(repo, root, None) == [lines[1]]


# ---------------------------------------------------------------- wired into close, bead new, hooks

import tomllib  # noqa: E402

import pytest  # noqa: E402
from conftest import hook, loom  # noqa: E402


def new_bead_with_paths(capsys: pytest.CaptureFixture[str], *paths: str) -> str:
    assert (
        loom.main(
            [
                "bead",
                "new",
                "--title",
                "T",
                "--acceptance",
                "`test -f src/feature.txt`",
                "--spec-id",
                "REQ-IO-01",
                "--paths",
                *paths,
            ]
        )
        == 0
    )
    return capsys.readouterr().out.strip().splitlines()[-1]


def test_close_off_scope_exits_2_until_a_reason_is_given(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bead = new_bead_with_paths(capsys, "src/")
    assert loom.main(["open", bead, "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "docs" / "x.md").write_text("doc\nchanged outside the bead's paths\n")
    git(repo, "commit", "-qam", "docs: x")  # committed, so it is the bead's change
    capsys.readouterr()
    assert loom.main(["close", bead]) == 2
    err = capsys.readouterr().err
    assert "docs/x.md" in err and "--off-scope" in err
    record_file = repo / "loom" / "evidence" / bead / "record.toml"
    assert "after" not in tomllib.loads(record_file.read_text())

    assert loom.main(["close", bead, "--off-scope", "the doc names the new file"]) == 0
    out = capsys.readouterr().out
    assert "lines  code" in out and "pace   lead" in out
    rec = tomllib.loads(record_file.read_text())
    assert rec["lines"]["code"] >= 0 and rec["pace"]["off_scope"] == ["docs/x.md"]
    assert rec["pace"]["off_scope_reason"] == "the doc names the new file"


def test_bead_new_requires_paths(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["bead", "new", "--title", "T", "--acceptance", "`true`"]) == 2
    assert "--paths" in capsys.readouterr().err


def test_hook_session_start_prints_the_metric_lines(repo: Path) -> None:
    assert loom.main(["claim", "tl-b1n.1"]) == 0
    out = hook(repo, "session-start", {}).stdout
    assert "lines  code" in out and "run    code" in out and "pace   lead" in out


def test_hook_stop_prints_run_line_and_never_blocks_on_a_metrics_error(repo: Path) -> None:
    result = hook(repo, "stop", {"stop_hook_active": False})
    assert result.code == 0 and "run    code" in result.stdout
    assert loom.main(["claim", "tl-b1n.1"]) == 0
    (repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").write_text("not toml [")
    start = hook(repo, "session-start", {})
    assert start.code == 0 and "loom metrics:" in start.stdout


def test_close_prints_what_it_stores(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bead = new_bead_with_paths(capsys, "src/", "docs/")
    assert loom.main(["open", bead, "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    capsys.readouterr()
    assert loom.main(["close", bead]) == 0
    out = capsys.readouterr().out
    rec = tomllib.loads((repo / "loom" / "evidence" / bead / "record.toml").read_text())
    assert rec["pace"]["closes"] == 1 and "closes 1" in out
    assert f"records {rec['lines']['records']} " in out


# ---------------------------------------------------------------- METRICS.html


def test_metrics_page_headline_pins_and_open_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path
    monkeypatch.chdir(repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.org")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / ".loom.toml").write_text(
        'root = "loom"\ntracker = "file"\n\n[metrics]\ncode = ["src/"]\ntests = ["src/tests/"]\n'
    )
    (repo / ".gitignore").write_text("loom/\n")  # records stay out of the run split, so the numbers are exact
    (repo / "src" / "tests").mkdir(parents=True)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init", "--date", "2026-12-13T09:00:00Z")
    c0 = git(repo, "rev-parse", "HEAD").strip()

    def commit(rel: str, at: str, subject: str) -> str:
        (repo / rel).write_text("a\nb\nc\nd\ne\n")
        git(repo, "add", "-A")
        monkeypatch.setenv("GIT_COMMITTER_DATE", at)
        git(repo, "commit", "-qm", subject, "--date", at)
        return git(repo, "rev-parse", "HEAD").strip()

    commit("src/feature.py", "2026-12-13T10:10:00Z", "feat: feature")
    c2 = commit("src/tests/test_feature.py", "2026-12-13T10:20:00Z", "test: feature")
    root = repo / "loom"
    for bead, text in {
        "a-1": f'schema = "evidence/2"\nbead = "a-1"\ntitle = "First"\n\n[before]\nsha = "{c0}"\nexit = 1\n'
        'at = "2026-12-13T10:00:00Z"\n\n[after]\nexit = 0\nat = "2026-12-13T10:30:00Z"\n\n'
        '[pace]\nlead = 10\ncloses = 2\noff_scope = ["docs.md"]\noff_scope_reason = "the doc names the file"\n\n'
        '[verdict]\nvalue = "PASS"\nat = "2026-12-13T10:35:00Z"\n',
        "a-2": f'schema = "evidence/2"\nbead = "a-2"\ntitle = "Second"\n\n[before]\nsha = "{c2}"\nexit = 1\n'
        'at = "2026-12-13T10:40:00Z"\n\n[park]\nreason = "owner call"\nat = "2026-12-13T11:00:00Z"\n',
    }.items():
        (root / "evidence" / bead).mkdir(parents=True)
        (root / "evidence" / bead / "record.toml").write_text(text)
    (root / "overrides.toml").write_text(
        '[[override]]\nwho = "owner"\nwhy = "hotfix"\nexpires = "2026-12-14T00:00:00Z"\n'
        'created = "2026-12-13T10:50:00Z"\npaths = ["src/"]\n'
    )
    (root / "reports").mkdir()
    (root / "reports" / "friction.md").write_text(
        "# Friction\n- 2026-12-13 10:55 close spent a run on a wrong command\n- F1 an undated line\n"
    )

    capsys.readouterr()
    assert loom.main(["metrics", "--html"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "open: loom/reports/METRICS.html"
    page = (root / "reports" / "METRICS.html").read_text()
    headline = {m["key"]: m["value"] for m in metrics_page.headline(metrics_page.collect(repo, root))}
    # close runs count closed work packages only: a-1 closed after 2 runs, the parked a-2 is not counted
    assert headline == {"records": "0.0 %", "test_code": "1.00", "closes": "2.0", "lead": "10 min"}
    for value in headline.values():
        assert f">{value}<" in page
    for kind in ("close", "park", "override", "off-scope", "friction"):
        assert f'text-anchor="end">{kind} <tspan class="sub">1</tspan>' in page, kind  # one lane per kind
    # one tick on the axis, one row in the Data: events table; the undated line is skipped
    assert page.count("close spent a run on a wrong command") == 2 and "an undated line" not in page
    assert 'data-copy="/loom:loom-claim a-2"' in page  # the parked work package's card names the next command
    assert "<script src=" not in page  # nothing loaded from outside
