"""Regression coverage for store integrity, generated files, and review recovery."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from conftest import git, hook, loom

from loomlib import beads, scope
from loomlib.common import LoomError


def test_store_refuses_conflict_even_after_requested_id(repo: Path) -> None:
    root = repo / "loom"
    path = root / "work" / "store.jsonl"
    path.write_text(json.dumps({"id": "tl-x"}) + "\n<<<<<<< HEAD\n=======\n>>>>>>> other\n")
    for operation in (
        lambda: beads.duplicate_ids(root),
        lambda: scope.store_item(root, "tl-x"),
    ):
        with pytest.raises(LoomError, match=r"conflict markers at lines 2, 3, 4"):
            operation()


def test_store_commit_guard_checks_index_not_clean_worktree(repo: Path) -> None:
    store = repo / "loom" / "work" / "store.jsonl"
    store.write_text("<<<<<<< HEAD\n=======\n>>>>>>> other\n")
    git(repo, "add", "loom/work/store.jsonl")
    store.write_text('{"id":"tl-x"}\n')
    result = hook(repo, "pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": "git commit -m change"}})
    assert result.code == 2
    assert "index at lines 1, 2, 3" in result.stderr


def test_valid_store_only_commit_passes_without_claim(repo: Path) -> None:
    store = repo / "loom" / "work" / "store.jsonl"
    store.write_text('{"id":"tl-x"}\n')
    git(repo, "add", "loom/work/store.jsonl")
    result = hook(repo, "pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": "git commit -m change"}})
    assert result.code == 0


def test_generated_output_can_change_after_close(repo: Path) -> None:
    (repo / ".loom.toml").write_text('generated = ["docs/tree.txt", "src/*"]\n')
    # Configuration is established before the evidence run.
    git(repo, "add", ".loom.toml")
    git(repo, "commit", "-qm", "configure generated output")
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    generated = repo / "docs" / "tree.txt"
    generated.write_text("before close\n")
    git(repo, "add", "docs/tree.txt")
    git(repo, "commit", "-qm", "generated output")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    record = tomllib.loads((repo / "loom/evidence/tl-b1n.1/record.toml").read_text())
    assert record["after"]["actual_files"] == ["src/feature.txt"]
    assert "docs/tree.txt" in record["after"]["outside_files"]
    generated.write_text("regenerated after close\n")
    git(repo, "add", "src/feature.txt", "docs/tree.txt")
    git(repo, "commit", "-qm", "feature")
    assert loom.main(["seal", "tl-b1n.1"]) == 0


def test_invalid_jsonl_reports_line(repo: Path) -> None:
    root = repo / "loom"
    store = root / "work" / "store.jsonl"
    store.write_text('{"id":"good"}\nnot json\n')
    with pytest.raises(LoomError, match=r"store.jsonl:2: invalid JSONL"):
        scope.store_item(root, "good")


def test_legacy_decision_review_opens_on_amendment_even_after_commit(repo: Path) -> None:
    from loomlib.trace import build

    path = repo / "loom/decisions/D-001.md"
    assert "review status" not in build(repo, repo / "loom").decisions["D-001"]
    path.write_text(path.read_text().replace("the first row is a header", "the first row is data"))
    git(repo, "add", "loom/decisions/D-001.md")
    git(repo, "commit", "-qm", "amend confirmed decision")
    graph = build(repo, repo / "loom")
    assert graph.decisions["D-001"]["review status"] == "open"
    assert any(end["kind"] == "decision-review-open" for end in graph.loose)
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 1
    assert loom.main(["decision-confirm", "D-001", "--by", "t"]) == 0
    assert "review status" not in build(repo, repo / "loom").decisions["D-001"]
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    path.write_text(path.read_text().replace("the first row is data", "the first row is a header"))
    assert build(repo, repo / "loom").decisions["D-001"]["review status"] == "open"


def test_verifier_detects_same_status_content_change(repo: Path, tmp_path: Path) -> None:
    from loomlib.review import tree_snapshot

    file = repo / "src/base.txt"
    file.write_text("first edit\n")
    before = tree_snapshot(repo)
    snap = tmp_path.parent / "snapshot.json"
    snap.write_text(json.dumps(before))
    assert loom.main(["review-compare", str(snap)]) == 0
    file.write_text("second edit\n")
    assert loom.main(["review-compare", str(snap)]) == 2
