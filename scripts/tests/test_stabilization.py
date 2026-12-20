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
    assert loom.main(["decision-question", "D-001"]) == 0  # #18: confirm checks the shown question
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


def test_check_ignores_generated_output_rewritten_with_the_evidence_commit(repo: Path) -> None:
    """#8: a hook rewrites a generated file when the evidence folder is committed after seal."""
    (repo / ".loom.toml").write_text('generated = ["docs/tree.txt"]\n')
    generated = repo / "docs" / "tree.txt"
    generated.write_text("before\n")
    git(repo, "add", ".loom.toml", "docs/tree.txt")
    git(repo, "commit", "-qm", "configure generated output")
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "src/feature.txt")
    git(repo, "commit", "-qm", "feature")
    assert loom.main(["seal", "tl-b1n.1"]) == 0
    generated.write_text("rewritten by the hook\n")
    git(repo, "add", "loom/evidence", "docs/tree.txt")
    git(repo, "commit", "-qm", "evidence")
    assert loom.main(["check", "--base", "main"]) == 0


def test_check_refuses_a_conflicted_store_instead_of_skipping(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """#10: the branch lookup must not turn a conflicted store into 'nothing to check'."""
    store = repo / "loom" / "work" / "store.jsonl"
    store.write_text('{"id":"tl-x"}\n<<<<<<< HEAD\n=======\n>>>>>>> other\n')
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feature")
    assert loom.main(["check", "--base", "main"]) != 0
    captured = capsys.readouterr()
    assert "conflict markers at lines 2, 3, 4" in captured.err
    assert "nothing to check" not in captured.out


def test_brief_status_names_conflict_lines(repo: Path) -> None:
    """#10: status --brief never fails a session start, but says where the markers are."""
    from loomlib.status import brief_lines

    (repo / "loom" / "work" / "store.jsonl").write_text("<<<<<<< HEAD\n=======\n>>>>>>> other\n")
    assert any("lines 1, 2, 3" in line for line in brief_lines(repo, repo / "loom"))


def test_review_compare_lists_paths_a_committing_writer_changed(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """#11: another writer who commits leaves a clean tree; the report still names the path."""
    from loomlib.review import tree_snapshot

    snap = tmp_path.parent / "snapshot-head.json"
    snap.write_text(json.dumps(tree_snapshot(repo)))
    (repo / "src" / "base.txt").write_text("other writer\n")
    git(repo, "commit", "-qam", "other writer")
    capsys.readouterr()
    assert loom.main(["review-compare", str(snap)]) == 2
    out = capsys.readouterr().out
    assert "another writer" in out and "src/base.txt" in out


def test_check_still_counts_a_generated_glob_under_the_loom_root(repo: Path) -> None:
    """#8: check uses close's rule: a loom-root path stays in scope even when a glob matches it."""
    (repo / ".loom.toml").write_text('generated = ["loom/*"]\n')
    git(repo, "add", ".loom.toml")
    git(repo, "commit", "-qm", "configure generated output")
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feature")
    assert loom.main(["seal", "tl-b1n.1"]) == 0
    decision = repo / "loom" / "decisions" / "D-001.md"
    decision.write_text(decision.read_text() + "\nedited after seal\n")
    git(repo, "commit", "-qam", "edit a decision")
    assert loom.main(["check", "--base", "main"]) == 1


def test_check_with_named_bead_refuses_a_conflicted_store(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """#10: `check --bead` skips the branch lookup; the store is still read first."""
    (repo / "loom" / "work" / "store.jsonl").write_text("<<<<<<< HEAD\n=======\n>>>>>>> other\n")
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feature")
    assert loom.main(["check", "--bead", "tl-b1n.1", "--base", "main"]) != 0
    assert "conflict markers at lines 1, 2, 3" in capsys.readouterr().err


def test_checkout_advice_needs_a_before_sha(repo: Path) -> None:
    """#9: without [before] sha, `git show :<path>` would read the index; never advise it."""
    from loomlib.evidence import checkout_restores_locks
    from loomlib.locks import source_hashes

    source = "def test_x():\n    assert True\n"
    (repo / "tests").mkdir()
    (repo / "tests" / "test_x.py").write_text(source)
    git(repo, "add", "tests/test_x.py")  # the locked source sits in the index
    record = {"before": {}, "locks": {"tests/test_x.py::test_x": source_hashes(source)["test_x"]}}
    assert checkout_restores_locks(repo, record, "tests/test_x.py") is False


def test_review_compare_says_when_committed_paths_are_unavailable(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """#11: a snapshot commit that no longer exists is reported, not silently reduced to HEAD."""
    from loomlib.review import tree_snapshot

    before = tree_snapshot(repo)
    before["head"] = "0" * 40
    snap = tmp_path.parent / "snapshot-gone.json"
    snap.write_text(json.dumps(before))
    capsys.readouterr()
    assert loom.main(["review-compare", str(snap)]) == 2
    assert "committed paths unavailable" in capsys.readouterr().out
