"""POC — not production code, may be deleted.

Tests for scripts/loom.py on a throwaway git repo with a committed bd export.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import tomllib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "loom.py"
spec = importlib.util.spec_from_file_location("loom", SCRIPT)
assert spec is not None and spec.loader is not None
loom = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loom)

BEADS = [
    {"id": "tl-b1n.1", "title": "Read a CSV with a header", "issue_type": "feature"},
    {"id": "tl-doc", "title": "Fix a typo", "issue_type": "chore"},
]
FAILING_TEST = "test -f src/feature.txt"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LOOM_ROOT", raising=False)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # no bd: read the committed export
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.org")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "config", "commit.gpgsign", "false")  # commits in test fixtures never use a signing agent
    (tmp_path / "loom" / "work").mkdir(parents=True)
    (tmp_path / "loom" / "work" / "beads.jsonl").write_text("\n".join(json.dumps(b) for b in BEADS) + "\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "base.txt").write_text("x\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "chore: init")
    git(tmp_path, "checkout", "-qb", "slice/tl-b1n.1")
    return tmp_path


def record(repo: Path, bead: str = "tl-b1n.1") -> dict:
    return tomllib.loads((repo / "loom" / "evidence" / bead / "record.toml").read_text())


def build_feature(repo: Path) -> None:
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")


def test_open_refuses_a_command_that_already_passes(repo: Path) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", "true"]) == 1
    assert not (repo / "loom" / "evidence" / "tl-b1n.1").exists()


def test_open_records_the_failing_before_state(repo: Path) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST, "--predict", "src/feature.txt"]) == 0
    rec = record(repo)
    assert rec["title"] == "Read a CSV with a header"
    assert rec["kind"] == "feature"
    assert rec["before"]["exit"] != 0
    assert "[exit 1]" in rec["before"]["output"]  # the tail lives in record.toml, no before.txt


def test_open_twice_is_refused(repo: Path) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 1


def test_open_unknown_bead_is_refused(repo: Path) -> None:
    assert loom.main(["open", "tl-nope", "--run", FAILING_TEST]) == 1


def test_close_records_after_state_and_prediction_miss(repo: Path) -> None:
    loom.main(
        [
            "open",
            "tl-b1n.1",
            "--run",
            FAILING_TEST,
            "--neighbour",
            "true",
            "--predict",
            "src/feature.txt",
            "src/other.txt",
        ]
    )
    build_feature(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 0
    after = record(repo)["after"]
    assert after["exit"] == 0
    assert after["neighbour_exit"] == 0
    assert after["actual_files"] == ["src/feature.txt"]
    assert after["prediction_miss"] == 1  # src/other.txt predicted, not touched


def test_close_fails_while_acceptance_still_fails(repo: Path) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    assert loom.main(["close", "tl-b1n.1"]) == 1


def test_check_passes_with_closed_evidence(repo: Path) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    build_feature(repo)
    loom.main(["close", "tl-b1n.1"])
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: evidence")
    assert loom.main(["check", "--base", "main"]) == 0


def test_check_fails_without_evidence_for_a_feature_touching_src(repo: Path) -> None:
    build_feature(repo)
    assert loom.main(["check", "--base", "main"]) == 1


def test_check_skips_types_outside_the_list(repo: Path) -> None:
    build_feature(repo)
    assert loom.main(["check", "--base", "main", "--bead", "tl-doc"]) == 0


def test_check_skips_a_branch_without_src_changes(repo: Path) -> None:
    (repo / "README.md").write_text("docs\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: readme")
    assert loom.main(["check", "--base", "main"]) == 0


def test_check_flags_stale_evidence(repo: Path) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    build_feature(repo)
    loom.main(["close", "tl-b1n.1"])
    (repo / "src" / "late.txt").write_text("changed after close\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: late change")
    assert loom.main(["check", "--base", "main"]) == 1


def test_check_requires_pass_verdict_when_asked(repo: Path, tmp_path: Path) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    build_feature(repo)
    loom.main(["close", "tl-b1n.1"])
    assert loom.main(["check", "--base", "main", "--require-verdict"]) == 1
    report = tmp_path / "report.md"
    report.write_text("PASS\n")
    assert loom.main(["verdict", "tl-b1n.1", "PASS", "--report", str(report)]) == 0
    assert loom.main(["check", "--base", "main", "--require-verdict"]) == 0


def test_pm_new_numbers_and_pm_check_demands_every_field(repo: Path) -> None:
    assert loom.main(["pm", "new", "--trigger", "fix-on-fix", "--beads", "tl-b1n.1"]) == 0
    assert loom.main(["pm", "new", "--trigger", "fix-on-fix", "--beads", "tl-b1n.1"]) == 0
    folder = repo / "loom" / "postmortems"
    assert sorted(p.name for p in folder.iterdir()) == ["PM-001.md", "PM-002.md"]
    assert loom.main(["pm", "check"]) == 1
    for path in folder.iterdir():
        text = path.read_text()
        for field in loom.PM_FIELDS:
            text = text.replace(f"- {field}: \n", f"- {field}: filled\n")
        path.write_text(text)
    assert loom.main(["pm", "check"]) == 0


def test_status_reports_fix_on_fix(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    build_feature(repo)
    loom.main(["close", "tl-b1n.1"])
    (repo / "src" / "feature.txt").write_text("fixed\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "fix(read): feature again")
    capsys.readouterr()
    assert loom.main(["status", "--brief"]) == 0
    out = capsys.readouterr().out
    assert "post-mortem due: tl-b1n.1" in out


def test_root_from_pyproject(repo: Path) -> None:
    (repo / "pyproject.toml").write_text('[tool.loom]\nroot = "design"\n')
    (repo / "design" / "work").mkdir(parents=True)
    (repo / "design" / "work" / "beads.jsonl").write_text(json.dumps(BEADS[0]) + "\n")
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    assert (repo / "design" / "evidence" / "tl-b1n.1" / "record.toml").is_file()


def test_dump_toml_round_trips_awkward_strings() -> None:
    data = {"run": 'uv run pytest -k "a and not b" \\ x', "files": ["a", "ü"], "t": {"n": 3, "ok": True}}
    assert tomllib.loads(loom.dump_toml(data)) == data


@pytest.mark.parametrize(
    "branch, expected",
    [
        ("slice/tl-b1n.1", "tl-b1n.1"),
        ("chore/integrate-tl-b1n.1", "tl-b1n.1"),
        ("feature/tl-b1n.1-read-csv", "tl-b1n.1"),
        ("chore/integrate-misc", None),
    ],
)
def test_bead_from_branch_resolves_only_real_beads(repo: Path, branch: str, expected: str | None) -> None:
    assert loom.bead_from_branch(repo, repo / "loom", branch) == expected
