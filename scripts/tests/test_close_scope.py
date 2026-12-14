"""Which changed files `close` attributes to the bead, and which it leaves out of the record.

Attributed: every file changed in the commits since the claim; uncommitted files that are
watched, under the bead's paths, predicted, named by an acceptance or criterion command, or
under the loom root. Close's own writes (its evidence folder, the tracker export) are never
attributed. Every other changed file lands in `[after] outside_files`.

Decision table for one uncommitted file (committed files are always attributed):

| watched | under paths | predicted | named by a command | under loom root | close writes it | result     |
|---------|-------------|-----------|--------------------|-----------------|-----------------|------------|
| yes     | any         | any       | any                | no              | no              | attributed |
| no      | yes         | any       | any                | no              | no              | attributed |
| no      | no          | yes       | any                | no              | no              | attributed |
| no      | no          | no        | yes                | no              | no              | attributed |
| no      | no          | no        | no                 | yes             | no              | attributed |
| any     | any         | any       | any                | yes             | yes             | own write  |
| no      | no          | no        | no                 | no              | no              | outside    |

Rows with "close writes it" and not "under loom root" are unreachable: close writes only
under the loom root.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import git, hook, loom

from loomlib import evidence, metrics, scope


def record(repo: Path, bead: str, root: str = "loom") -> dict:
    return tomllib.loads((repo / root / "evidence" / bead / "record.toml").read_text())


def new_bead(capsys: pytest.CaptureFixture[str], *paths: str) -> str:
    """A file-store bead with `paths`, acceptance `test -f src/feature.txt`."""
    argv = ["bead", "new", "--title", "T", "--acceptance", "`test -f src/feature.txt`", "--spec-id", "REQ-IO-01"]
    assert loom.main([*argv, "--paths", *paths]) == 0
    return capsys.readouterr().out.strip().splitlines()[-1]


def stray_files(repo: Path) -> None:
    """A tracked file modified locally and an untracked file, both unrelated to any bead."""
    (repo / "notes.local.json").write_text('{"local": true, "edited": "after the claim"}\n')
    (repo / "tracker-export.jsonl").write_text('{"id": "x"}\n{"id": "y"}\n')


@pytest.fixture
def with_notes(repo: Path) -> Path:
    """The conftest repo plus a committed notes.local.json the bead never touches."""
    (repo / "notes.local.json").write_text('{"local": true}\n')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: local notes")
    return repo


def test_close_leaves_unrelated_dirty_and_untracked_files_out(
    with_notes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = with_notes
    bead = new_bead(capsys, "src/")
    assert loom.main(["open", bead, "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "src/feature.txt")
    git(repo, "commit", "-qm", "feat: feature")
    stray_files(repo)
    capsys.readouterr()

    assert loom.main(["close", bead]) == 0
    out = capsys.readouterr().out
    after = record(repo, bead)["after"]
    strays = {"notes.local.json", "tracker-export.jsonl"}
    assert "src/feature.txt" in after["actual_files"]
    assert strays.isdisjoint(after["actual_files"])
    assert strays.isdisjoint(item.rsplit(":", 1)[0] for item in after["fingerprint"])
    assert after["outside_files"] == sorted(strays)
    assert record(repo, bead)["lines"]["other"] == 1  # src/feature.txt only; the strays add 3 lines
    assert record(repo, bead)["pace"]["off_scope"] == []
    assert "2 changed file(s) outside the bead left out of the record: notes.local.json, tracker-export.jsonl" in out


def test_close_still_refuses_a_committed_file_outside_the_paths(
    with_notes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = with_notes
    bead = new_bead(capsys, "src/")
    assert loom.main(["open", bead, "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "docs" / "x.md").write_text("doc\nchanged outside the bead's paths\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature and doc")
    stray_files(repo)
    capsys.readouterr()
    assert loom.main(["close", bead]) == 2
    err = capsys.readouterr().err
    assert "docs/x.md" in err and "notes.local.json" not in err and "tracker-export.jsonl" not in err


def test_close_attributes_uncommitted_watched_predicted_and_named_files(
    with_notes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = with_notes
    (repo / "checks").mkdir()
    probe = "import pathlib, sys\nsys.exit(not pathlib.Path('src/feature.txt').is_file())\n"
    (repo / "checks" / "probe.py").write_text(probe)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "test: probe")
    run = f"{shlex.quote(sys.executable)} checks/probe.py"
    assert loom.main(["open", "tl-b1n.1", "--run", run, "--predict", "docs/plan.md"]) == 0
    (repo / "checks" / "probe.py").write_text(
        "import pathlib, sys\n\nsys.exit(not pathlib.Path('src/feature.txt').is_file())\n"
    )
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "docs" / "plan.md").write_text("plan\n")
    stray_files(repo)
    capsys.readouterr()

    assert loom.main(["close", "tl-b1n.1"]) == 0
    after = record(repo, "tl-b1n.1")["after"]
    for path in ("src/feature.txt", "docs/plan.md", "checks/probe.py"):
        assert path in after["actual_files"]
    fingerprinted = {item.rsplit(":", 1)[0] for item in after["fingerprint"]}
    assert "src/feature.txt" in fingerprinted
    assert after["outside_files"] == ["notes.local.json", "tracker-export.jsonl"]
    assert after["prediction_miss"] == 2  # checks/probe.py and src/feature.txt were not predicted


def test_close_does_not_attribute_the_tracker_export_it_writes(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_export(repo_: Path, root: Path) -> None:
        export = root / "work" / "beads.jsonl"
        export.write_text(export.read_text() + json.dumps({"id": "tl-new", "title": "exported"}) + "\n")

    monkeypatch.setattr(evidence, "refresh_bead_export", fake_export)
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    capsys.readouterr()
    assert loom.main(["close", "tl-b1n.1"]) == 0
    after = record(repo, "tl-b1n.1")["after"]
    assert "loom/work/beads.jsonl" not in after["actual_files"]
    assert "loom/work/beads.jsonl" not in after.get("outside_files", [])
    assert after["actual_files"] == ["src/feature.txt"]


def init_repo(repo: Path, loom_toml: str) -> None:
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.org")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / ".loom.toml").write_text(loom_toml)
    (repo / "src").mkdir()
    (repo / "src" / "base.py").write_text("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")


def open_record(repo: Path, root: str, bead: str) -> None:
    """A minimal open record whose claim commit is HEAD."""
    sha = git(repo, "rev-parse", "HEAD").strip()
    folder = repo / root / "evidence" / bead
    folder.mkdir(parents=True)
    folder.joinpath("record.toml").write_text(
        f'schema = "evidence/2"\nbead = "{bead}"\n\n[before]\nsha = "{sha}"\nexit = 1\nat = "2026-12-13T10:00:00Z"\n'
    )


def test_a_configured_root_puts_its_record_files_under_records(tmp_path: Path) -> None:
    repo = tmp_path
    init_repo(repo, 'root = "design"\n')
    open_record(repo, "design", "t-1")
    (repo / "design" / "decisions").mkdir(parents=True)
    (repo / "design" / "decisions" / "D-001.md").write_text("## D-001\n- decision: a header row\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: D-001")
    lines = metrics.record_for_close(repo, repo / "design", "t-1")["lines"]
    assert lines["records"] > 0 and lines["other"] == 0
    assert metrics.categories(repo, repo / "design")["records"] == ["design/"]


def test_an_explicit_metrics_records_prefix_still_wins(tmp_path: Path) -> None:
    init_repo(tmp_path, 'root = "design"\n\n[metrics]\nrecords = ["notes/"]\n')
    assert metrics.categories(tmp_path, tmp_path / "design")["records"] == ["notes/"]


def test_metrics_table_without_records_uses_the_root(tmp_path: Path) -> None:
    init_repo(tmp_path, 'root = "design"\n\n[metrics]\ncode = ["src/"]\n')
    assert metrics.categories(tmp_path, tmp_path / "design")["records"] == ["design/"]


def test_classify_splits_committed_uncommitted_and_own(tmp_path: Path) -> None:
    repo = tmp_path
    init_repo(repo, 'root = "loom"\nwatch = "src/"\n')
    (repo / "notes.local.json").write_text("{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "notes")
    open_record(repo, "loom", "t-1")
    base = git(repo, "rev-parse", "HEAD").strip()
    (repo / "lib").mkdir()
    (repo / "lib" / "committed.py").write_text("y = 2\n")
    git(repo, "add", "lib/committed.py")
    git(repo, "commit", "-qm", "feat")
    (repo / "src" / "base.py").write_text("x = 2\n")
    (repo / "notes.local.json").write_text('{"a": 1}\n')
    (repo / "loom" / "work").mkdir(parents=True)
    (repo / "loom" / "work" / "beads.jsonl").write_text("{}\n")
    (repo / "loom" / "decisions").mkdir()
    (repo / "loom" / "decisions" / "D-001.md").write_text("d\n")
    rec = {"bead": "t-1", "before": {"sha": base}, "predicted_files": [], "run": "true"}
    found = scope.classify(repo, repo / "loom", rec, paths=None)
    assert found.attributed == ["lib/committed.py", "loom/decisions/D-001.md", "src/base.py"]
    assert found.own == ["loom/evidence/t-1/record.toml", "loom/work/beads.jsonl"]
    assert found.outside == ["notes.local.json"]


def test_classify_without_changes_is_empty(tmp_path: Path) -> None:
    init_repo(tmp_path, 'root = "loom"\n')
    base = git(tmp_path, "rev-parse", "HEAD").strip()
    found = scope.classify(tmp_path, tmp_path / "loom", {"bead": "t-1", "before": {"sha": base}}, paths=None)
    assert (found.attributed, found.own, found.outside) == ([], [], [])


def test_a_path_prefix_does_not_match_a_longer_sibling(tmp_path: Path) -> None:
    """`src/` attributes src/a.py, not srcx/a.py; a path without a slash matches itself."""
    init_repo(tmp_path, 'root = "loom"\nwatch = "nothing/"\n')
    base = git(tmp_path, "rev-parse", "HEAD").strip()
    (tmp_path / "srcx").mkdir()
    (tmp_path / "srcx" / "a.py").write_text("a\n")
    (tmp_path / "src" / "a.py").write_text("a\n")
    (tmp_path / "Makefile").write_text("all:\n")
    rec = {"bead": "t-1", "before": {"sha": base}}
    found = scope.classify(tmp_path, tmp_path / "loom", rec, paths=["src/", "Makefile"])
    assert found.attributed == ["Makefile", "src/a.py"]
    assert found.outside == ["srcx/a.py"]


def test_guard_invariant_every_watched_changed_file_is_attributed(tmp_path: Path) -> None:
    init_repo(tmp_path, 'root = "loom"\nwatch = "src/,lib/"\n')
    base = git(tmp_path, "rev-parse", "HEAD").strip()
    for rel in ("src/a.py", "src/deep/b.py", "lib/c.py", "other/d.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x\n")
    subprocess.run(["git", "rm", "-q", "src/base.py"], cwd=tmp_path, check=True)
    found = scope.classify(tmp_path, tmp_path / "loom", {"bead": "t-1", "before": {"sha": base}}, paths=None)
    assert found.attributed == ["lib/c.py", "src/a.py", "src/base.py", "src/deep/b.py"]
    assert found.outside == ["other/d.py"]


def test_metrics_page_survives_a_claim_commit_that_is_gone(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A squash-merged or rebased claim commit leaves the bead's row unmeasured, never a crash."""
    folder = repo / "loom" / "evidence" / "tl-b1n.1"
    folder.mkdir(parents=True)
    folder.joinpath("record.toml").write_text(
        'schema = "evidence/2"\nbead = "tl-b1n.1"\n\n[before]\nsha = "0000000000000000000000000000000000000001"\n'
        'exit = 1\nat = "2026-12-13T10:00:00Z"\n'
    )
    assert loom.main(["metrics", "--html"]) == 0
    assert "open: loom/reports/METRICS.html" in capsys.readouterr().out
    assert hook(repo, "session-start", {}).code == 0


def test_seal_after_close_ignores_edits_to_outside_files(with_notes: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = with_notes
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    stray_files(repo)
    assert loom.main(["close", "tl-b1n.1"]) == 0
    (repo / "notes.local.json").write_text('{"edited": "again after close"}\n')
    git(repo, "add", "src/feature.txt")
    git(repo, "commit", "-qm", "feat: feature")
    assert loom.main(["seal", "tl-b1n.1"]) == 0
    (repo / "src" / "feature.txt").write_text("changed after close\n")
    assert loom.main(["seal", "tl-b1n.1"]) == 1
