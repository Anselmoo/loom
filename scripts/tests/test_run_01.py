"""progress bar, parallel streams and the status line, shown without asking.

Bar and mark characters are written as escapes so this file and its output stay ASCII.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import SCRIPT, hook, loom

from loomlib import metrics, progress

FULL, EMPTY, WARN = "█", "░", "⚠"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


# ---------------------------------------------------------------- _closes


def test_closes_prefers_the_stored_pace_closes() -> None:
    assert metrics._closes({"closes": 1}, {"pace": {"closes": 3}, "close": {"runs": 2}, "after": {}}) == 3
    assert metrics._closes({}, {"pace": {"closes": 3}, "after": {}}) == 3
    assert metrics._closes({"closes": 2}, {"close": {"runs": 5}, "after": {}}) == 2
    assert metrics._closes({}, {"close": {"runs": 5}, "after": {}}) == 5
    assert metrics._closes({}, {"after": {}}) == 1
    assert metrics._closes({}, {"before": {}}) == 0


# ---------------------------------------------------------------- progress_line


def beads(closed: int, total: int, **extra: list[dict]) -> list[dict]:
    rows = [{"id": f"b-{i}", "status": "closed" if i < closed else "open"} for i in range(total)]
    return rows + [b for group in extra.values() for b in group]


def test_progress_line_counts_and_stop_in() -> None:
    rows = beads(4, 20) + [
        {"id": "p", "status": "open", "parked": True},
        {"id": "c1", "status": "in_progress"},
        {"id": "c2", "status": "in_progress", "unmerged": True},
        {"id": "u", "status": "open", "unmerged": True},
    ]
    line = progress.progress_line(rows, 6, 4)
    assert line.startswith("progress  ")
    assert "4/24 closed · 1 parked · 2 claimed · 2 closed, unmerged · stop in 2" in line
    assert "STOP" not in line
    bar = line.split()[1]
    assert len(bar) == 20 and set(bar) <= {FULL, EMPTY}


def test_progress_line_stop_at_zero_tells_to_report() -> None:
    line = progress.progress_line(beads(6, 10), 6, 6)
    assert line.endswith("stop in 0 · STOP: report to the owner")
    assert progress.progress_line(beads(5, 10), 6, 5).endswith("stop in 1")
    assert progress.progress_line(beads(7, 10), 6, 1).endswith("stop in 5")


@pytest.mark.parametrize(
    ("closed", "expected"),
    [(0, 0), (1, 1), (5, 5), (6, 6), (7, 1), (12, 6), (13, 1)],
)
def test_closed_since_stop_counts_a_full_round_as_due(closed: int, expected: int) -> None:
    assert progress.closed_since_stop(closed, 6) == expected


def test_bar_edges() -> None:
    assert progress.bar(0, 0, 20) == EMPTY * 20
    assert progress.bar(24, 24, 20) == FULL * 20
    assert progress.bar(23, 24, 20).count(FULL) < 20
    assert progress.bar(1, 24, 20).count(FULL) >= 1
    assert progress.bar(0, 24, 6) == EMPTY * 6


def test_annotate_marks_parked_and_closed_unmerged_from_records() -> None:
    tracker = [{"id": "a", "status": "open"}, {"id": "b", "status": "in_progress"}, {"id": "c", "status": "closed"}]
    records = {"a": {"park": {"reason": "x"}}, "b": {"after": {"exit": 0}}, "c": {"after": {"exit": 0}}}
    marked = {b["id"]: b for b in progress.annotate(tracker, records)}
    assert marked["a"].get("parked") and not marked["a"].get("unmerged")
    assert marked["b"].get("unmerged")
    assert not marked["c"].get("unmerged")  # closed in the tracker: merged


# ---------------------------------------------------------------- streams


def test_streams_lines_format_and_idle_boundary() -> None:
    row = {"branch": "bead/a", "bead": "a-1", "age_min": 125, "lead": "6 min", "closes": 1, "drift": 0, "idle_min": 29}
    (line,) = progress.streams_lines([row])
    assert line == "streams   bead/a  a-1  claimed 2h05m · lead 6 min · closes 1 · drift 0"
    assert progress.streams_lines([{**row, "drift": 1}])[0].endswith("closes 1 · drift 1")
    assert progress.streams_lines([{**row, "idle_min": 30}])[0].endswith(f"· {WARN} idle 30m")
    assert progress.streams_lines([{**row, "idle_min": 31}])[0].endswith(f"· {WARN} idle 31m")
    assert progress.streams_lines([]) == []


def write_claim(worktree: Path, branch: str, bead: str) -> None:
    folder = worktree / "loom" / ".state" / "claims"
    folder.mkdir(parents=True, exist_ok=True)
    at = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (folder / f"{branch.replace('/', '__')}.toml").write_text(
        f'bead = "{bead}"\nmode = "bead"\nbranch = "{branch}"\nat = "{at}"\n'
    )


def test_streams_two_claims_in_two_worktrees_and_none(repo: Path) -> None:
    root = repo / "loom"
    assert progress.streams_for(repo, root) == []  # the fixture has no claim yet
    git(repo, "checkout", "-q", "main")
    parent = repo.parent
    for name in ("wt-a", "wt-b"):
        git(repo, "worktree", "add", "-q", "-b", f"bead/{name}", str(parent / f"{repo.name}-{name}"))
    write_claim(parent / f"{repo.name}-wt-a", "bead/wt-a", "tl-b1n.1")
    write_claim(parent / f"{repo.name}-wt-b", "bead/wt-b", "tl-two")
    lines = progress.streams_for(repo, root)
    assert len(lines) == 2
    assert lines[0].startswith("streams   bead/wt-a  tl-b1n.1  claimed ")
    assert lines[1].startswith("streams   bead/wt-b  tl-two  claimed ")
    assert all("lead " in line and "closes 0" in line for line in lines)
    assert all(WARN not in line for line in lines)


def test_streams_drift_counts_product_files_since_the_base(repo: Path) -> None:
    """product = watch minus test folders; base = the merge-base with main without a record.

    The worktree changes one product file (src/), one test file (scripts/tests/, watched but a
    test folder) and one unwatched file (docs/): drift 1. A fresh worktree shows drift 0.
    """
    root = repo / "loom"
    git(repo, "checkout", "-q", "main")
    (repo / ".loom.toml").write_text('root = "loom"\nwatch = "src/,scripts/"\n')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: watch scripts")
    parent = repo.parent
    for name in ("wt-d", "wt-e"):
        git(repo, "worktree", "add", "-q", "-b", f"bead/{name}", str(parent / f"{repo.name}-{name}"))
    changed = parent / f"{repo.name}-wt-d"
    write_claim(changed, "bead/wt-d", "tl-b1n.1")
    write_claim(parent / f"{repo.name}-wt-e", "bead/wt-e", "tl-two")
    (changed / "src" / "feature.txt").write_text("f\n")
    (changed / "scripts" / "tests").mkdir(parents=True)
    (changed / "scripts" / "tests" / "test_feature.py").write_text("def test_f():\n    pass\n")
    git(changed, "add", "src/feature.txt")
    git(changed, "commit", "-qm", "feat: feature")
    (changed / "docs" / "x.md").write_text("changed\n")
    lines = progress.streams_for(repo, root)
    assert len(lines) == 2
    assert lines[0].startswith("streams   bead/wt-d") and " · drift 1" in lines[0]
    assert lines[1].startswith("streams   bead/wt-e") and " · drift 0" in lines[1]


# ---------------------------------------------------------------- statusline


def run_statusline(stdin: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "statusline"],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=cwd,
    )


def test_statusline_survives_bad_bytes_and_an_ascii_locale(repo: Path) -> None:
    env = {**os.environ, "PYTHONIOENCODING": "ascii"}
    command = [sys.executable, str(SCRIPT), "statusline"]
    junk = subprocess.run(command, input=b"\xff\xfe", capture_output=True, cwd=repo, env=env)
    assert (junk.returncode, junk.stdout, junk.stderr) == (0, b"", b"")
    good = json.dumps({"cwd": str(repo)}).encode()
    out = subprocess.run(command, input=good, capture_output=True, cwd=repo, env=env)
    assert out.returncode == 0 and out.stderr == b""
    assert out.stdout.decode("utf-8").startswith(f"loom {EMPTY * 6} 0/3")


def test_statusline_in_a_loom_repo_prints_one_line(repo: Path) -> None:
    out = run_statusline(json.dumps({"workspace": {"current_dir": str(repo)}}), repo)
    assert out.returncode == 0 and out.stderr == ""
    lines = out.stdout.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("loom ") and "0/3 · 0 parallel · stop in 6" in lines[0]
    assert progress.statusline(json.dumps({"cwd": str(repo)})) == lines[0]


def test_statusline_outside_a_repo_or_with_bad_json_prints_nothing(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    plain = tmp_path_factory.mktemp("plain")
    for stdin in (json.dumps({"workspace": {"current_dir": str(plain)}}), "{not json", "", "[]"):
        out = run_statusline(stdin, plain)
        assert (out.returncode, out.stdout, out.stderr) == (0, "", ""), stdin
    git(plain, "init", "-q")
    assert progress.statusline(json.dumps({"cwd": str(plain)})) == ""  # a git repo without loom


# ---------------------------------------------------------------- setup, status, hooks


def test_setup_statusline_prints_valid_json_with_an_absolute_path(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert loom.main(["setup", "--statusline"]) == 0
    out = capsys.readouterr().out
    data, end = json.JSONDecoder().raw_decode(out)
    command = data["statusLine"]["command"]
    assert data["statusLine"]["type"] == "command" and data["statusLine"]["refreshInterval"] == 10
    script = command.split()[1].strip("'\"")
    assert command.startswith("python3 ") and command.endswith(" statusline")
    assert Path(script).is_absolute() and Path(script).resolve() == SCRIPT.resolve()
    assert "statusLine" in out[end:] and "absolute path" in out[end:]
    assert not (repo / "CLAUDE.md").exists()  # the snippet only; no agent file written


def test_status_prints_the_progress_line_first(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert loom.main(["status"]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("progress  ")


def test_hooks_print_the_progress_line(repo: Path) -> None:
    start = hook(repo, "session-start", {"source": "startup"})
    assert start.code == 0 and "progress  " in start.stdout and "0/3 closed" in start.stdout
    assert start.stdout.index("progress  ") < start.stdout.index("run    code")
    assert start.stdout.splitlines()[0].startswith("progress  ")
    stopped = hook(repo, "stop", {"stop_hook_active": False})
    message = json.loads(stopped.stdout)["systemMessage"]
    assert stopped.code == 0 and message.startswith("progress  ") and "run    code" in message
