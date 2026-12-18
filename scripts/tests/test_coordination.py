"""Opt-in coordination snapshots: source commits, not mutable shared worktrees."""

from pathlib import Path

import pytest
from conftest import git, write_chain

from loomlib.common import LoomError
from loomlib.coordination import binding, sync_snapshot, verify_record, verify_snapshot
from loomlib.evidence import load_record, open_record

URL = "https://example.invalid/tally-coordination.git"


@pytest.fixture
def central(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("coordination")
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.org")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    git(path, "remote", "add", "origin", URL)
    write_chain(path / "projects/tally")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "Initial decisions")
    (repo / ".loom.toml").write_text(f'[tool.loom.coordination]\nrepository = "{URL}"\nproject = "tally"\n')
    return path


def revision(path: Path) -> str:
    return git(path, "rev-parse", "HEAD").strip()


def test_legacy_opt_out(repo):
    assert binding(repo, repo / "loom") is None


def test_sync_pins_committed_documents(repo, central):
    root = repo / "loom"
    sha = revision(central)
    (central / "projects/tally/BRIEF.md").write_text("uncommitted")
    sync_snapshot(repo, root, central, sha)
    result = binding(repo, root)
    assert result is not None
    assert result["commit"] == sha
    assert verify_snapshot(repo, root, central) == result
    assert "uncommitted" not in (root / "BRIEF.md").read_text()
    assert (root / "work/beads.jsonl").is_file()
    (root / "BRIEF.md").write_text("tampered")
    with pytest.raises(LoomError, match="snapshot"):
        binding(repo, root)


def test_migration_refuses_overwrite(repo, central):
    root = repo / "loom"
    (root / "BRIEF.md").write_text("local decision")
    with pytest.raises(LoomError, match="migration"):
        sync_snapshot(repo, root, central, revision(central))
    assert (root / "BRIEF.md").read_text() == "local decision"
    assert not (root / "coordination.json").exists()


def test_reject_wrong_source_and_symlink(repo, central):
    root = repo / "loom"
    git(central, "remote", "set-url", "origin", "https://example.invalid/other.git")
    with pytest.raises(LoomError, match="origin"):
        sync_snapshot(repo, root, central, revision(central))
    git(central, "remote", "set-url", "origin", URL)
    (central / "projects/tally/decisions/link.md").symlink_to("/etc/passwd")
    git(central, "add", "-A")
    git(central, "commit", "-qm", "Unsafe symlink")
    with pytest.raises(LoomError, match="regular"):
        sync_snapshot(repo, root, central, revision(central))


def test_records_are_pinned_and_update_refuses_active_claim(repo, central):
    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    assert open_record(repo, root, "tl-b1n.1", "false", "", [], False) == 0
    record = load_record(root, "tl-b1n.1")
    assert record["coordination"] == binding(repo, root)
    verify_record(repo, root, record)
    folder = root / ".state/claims"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "active.toml").write_text("active = true")
    (central / "projects/tally/BRIEF.md").write_text("# Updated brief\n")
    git(central, "add", "-A")
    git(central, "commit", "-qm", "Update brief")
    with pytest.raises(LoomError, match="claim"):
        sync_snapshot(repo, root, central, revision(central))
    (folder / "active.toml").unlink()
    sync_snapshot(repo, root, central, revision(central))
    with pytest.raises(LoomError, match="pin"):
        verify_record(repo, root, record)


def test_cli_guard_and_claim(repo, central):
    import subprocess
    import sys

    from conftest import SCRIPT, edit

    from loomlib.claims import current_claim

    def cli(*args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=repo, capture_output=True, text=True, check=False
        )

    root = repo / "loom"
    assert cli("coordination", "sync", "--checkout", str(central), "--revision", revision(central)).returncode == 0
    assert cli("coordination", "verify", "--checkout", str(central)).returncode == 0
    assert "read-only" in edit(repo, "loom/BRIEF.md").stderr
    result = cli("decision-confirm", "D-001", "--by", "t")
    assert result.returncode != 0
    assert "source" in result.stderr
    assert verify_snapshot(repo, root)["commit"] == revision(central)
    result = cli("claim", "tl-b1n.1", "--no-bd")
    assert result.returncode == 0, result.stderr
    claim = current_claim(repo, root)
    assert claim is not None
    assert claim["coordination"] == binding(repo, root)
    (root / "BRIEF.md").write_text("bad")
    assert "snapshot" in edit(repo, "src/base.txt").stderr
    assert cli("close", "tl-b1n.1").returncode != 0
    assert cli("check", "--bead", "tl-b1n.1").returncode != 0


def test_two_independent_checkouts_agree(repo, central, tmp_path_factory):
    other = tmp_path_factory.mktemp("worker")
    git(other, "clone", "--quiet", str(repo), ".")
    (other / ".loom.toml").write_bytes((repo / ".loom.toml").read_bytes())
    sha = revision(central)
    a = sync_snapshot(repo, repo / "loom", central, sha)
    b = sync_snapshot(other, other / "loom", central, sha)
    assert a == b
    (repo / "loom/lessons").mkdir()
    (repo / "loom/lessons/untracked.md").write_text("not in source")
    with pytest.raises(LoomError, match="snapshot"):
        verify_snapshot(repo, repo / "loom")
    assert verify_snapshot(other, other / "loom") == b


def test_commit_guard_rejects_incomplete_staging(repo, central):
    from conftest import bash

    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    # The manifest belongs in the same product commit as the documents.
    git(repo, "add", ".loom.toml")
    result = bash(repo, "git commit -m 'configure shared documents'")
    assert result.code == 2
    assert "snapshot" in result.stderr
    git(repo, "add", "loom/coordination.json")
    assert bash(repo, "git commit -m 'configure shared documents'").code == 0
    # Even a valid worktree cannot authorize a different staged version.
    original = (root / "BRIEF.md").read_bytes()
    (root / "BRIEF.md").write_text("wrong")
    git(repo, "add", "loom/BRIEF.md")
    (root / "BRIEF.md").write_bytes(original)
    assert bash(repo, "git commit -m 'wrong staging'").code == 2


def test_failed_pin_check_does_not_leave_empty_evidence(repo, central):
    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    with pytest.raises(LoomError, match="snapshot"):
        open_record(repo, root, "tl-b1n.1", "echo changed > loom/BRIEF.md; false")
    assert not (root / "evidence/tl-b1n.1").exists()


def test_open_succeeds_over_empty_evidence_left_by_failed_pin_check(repo, central):
    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    (root / "evidence/tl-b1n.1").mkdir(parents=True)
    assert open_record(repo, root, "tl-b1n.1", "false") == 0
    assert load_record(root, "tl-b1n.1")["before"]["exit"] == 1


def test_source_ignores_git_replacement_refs(repo, central):
    pinned = revision(central)
    original = git(central, "show", f"{pinned}:projects/tally/BRIEF.md")
    (central / "projects/tally/BRIEF.md").write_text("# Replacement\n")
    git(central, "add", "-A")
    git(central, "commit", "-qm", "Replacement")
    git(central, "replace", pinned, revision(central))
    sync_snapshot(repo, repo / "loom", central, pinned)
    assert (repo / "loom/BRIEF.md").read_text() == original


def test_executable_snapshot_document_fails_verification(repo, central):
    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    (root / "BRIEF.md").chmod(0o755)
    with pytest.raises(LoomError, match="regular"):
        binding(repo, root)


def test_read_only_match_ignores_case():
    from loomlib.coordination import read_only

    assert read_only("BRIEF.md") and read_only("brief.md") and read_only("Decisions/D-001.MD")
    assert read_only("COORDINATION.json")
    assert not read_only("notes/x.md") and not read_only("decisions/sub/x.md")


def test_edit_guard_refuses_case_alias_of_shared_document(repo, central):
    from conftest import edit

    sync_snapshot(repo, repo / "loom", central, revision(central))
    assert "read-only" in edit(repo, "loom/brief.md").stderr
    assert "read-only" in edit(repo, "LOOM/Decisions/D-001.md").stderr


def test_malformed_coordination_blocks_only_shared_and_watched_edits(repo):
    from conftest import edit

    (repo / ".loom.toml").write_text("[tool.loom]\ncoordination = true\n")
    assert edit(repo, "docs/x.md").code == 0
    assert "coordination requires" in edit(repo, "loom/BRIEF.md").stderr
    assert "coordination requires" in edit(repo, "src/base.txt").stderr


def test_interrupted_update_recovers_by_running_the_same_sync(repo, central, monkeypatch):
    from loomlib import coordination

    root = repo / "loom"
    sync_snapshot(repo, root, central, revision(central))
    (central / "projects/tally/lessons").mkdir()
    (central / "projects/tally/lessons/L-001.md").write_text("# New lesson\n")
    git(central, "add", "-A")
    git(central, "commit", "-qm", "Add lesson")
    real = coordination._write

    def stop_before_manifest(path, data):
        if path.name == "coordination.json":
            raise KeyboardInterrupt
        real(path, data)

    monkeypatch.setattr(coordination, "_write", stop_before_manifest)
    with pytest.raises(KeyboardInterrupt):
        sync_snapshot(repo, root, central, revision(central))
    monkeypatch.setattr(coordination, "_write", real)
    with pytest.raises(LoomError, match="snapshot"):
        verify_snapshot(repo, root)
    assert sync_snapshot(repo, root, central, revision(central))["commit"] == revision(central)
    (root / "BRIEF.md").write_text("edited by hand")
    with pytest.raises(LoomError, match="snapshot"):
        sync_snapshot(repo, root, central, revision(central))


def committed_snapshot(repo: Path, central: Path) -> None:
    sync_snapshot(repo, repo / "loom", central, revision(central))
    git(repo, "add", ".loom.toml", "loom")
    git(repo, "commit", "-qm", "Shared documents")


def newer_source(central: Path) -> str:
    (central / "projects/tally/BRIEF.md").write_text("# Brief B\n")
    git(central, "add", "-A")
    git(central, "commit", "-qm", "Brief B")
    return revision(central)


def test_commit_guard_refuses_partial_or_worktree_commit_of_a_changed_snapshot(repo, central):
    from conftest import bash

    committed_snapshot(repo, central)
    sync_snapshot(repo, repo / "loom", central, newer_source(central))
    assert bash(repo, "git add loom && git commit -m sync").code == 2
    git(repo, "add", "loom")
    result = bash(repo, "git commit -m sync -- loom/BRIEF.md")
    assert result.code == 2
    assert "plain" in result.stderr
    assert bash(repo, "git commit -m sync").code == 0


def test_commit_guard_allows_unrelated_commit_while_a_new_snapshot_is_unstaged(repo, central):
    from conftest import bash

    committed_snapshot(repo, central)
    sync_snapshot(repo, repo / "loom", central, newer_source(central))
    (repo / "docs/x.md").write_text("other work\n")
    git(repo, "add", "docs/x.md")
    assert bash(repo, "git commit -m unrelated").code == 0


def test_commit_guard_allows_commit_all_when_the_snapshot_is_unchanged(repo, central):
    from conftest import bash

    committed_snapshot(repo, central)
    (repo / "docs/x.md").write_text("other work\n")
    assert bash(repo, "git commit -am unrelated").code == 0


def test_commit_guard_requires_the_configuration_in_the_commit(repo, central):
    from conftest import bash

    sync_snapshot(repo, repo / "loom", central, revision(central))
    git(repo, "add", "loom")
    result = bash(repo, "git commit -m snapshot")
    assert result.code == 2
    assert "configuration" in result.stderr


def test_commit_guard_refuses_a_staged_symlink_document(repo, central):
    from conftest import bash

    committed_snapshot(repo, central)
    blob = git(repo, "hash-object", "-w", "loom/BRIEF.md").strip()
    git(repo, "update-index", "--cacheinfo", f"120000,{blob},loom/BRIEF.md")
    result = bash(repo, "git commit -m symlink")
    assert result.code == 2
    assert "regular" in result.stderr


def test_stray_manifest_is_ignored_without_configuration(repo):
    import subprocess
    import sys

    from conftest import SCRIPT, bash

    root = repo / "loom"
    (root / "coordination.json").write_text("")
    assert binding(repo, root) is None
    assert open_record(repo, root, "tl-b1n.1", "false") == 0
    (repo / "docs/x.md").write_text("other work\n")
    assert bash(repo, "git commit -am unrelated").code == 0
    with pytest.raises(LoomError, match="ignored"):
        verify_snapshot(repo, root)
    status = subprocess.run(
        [sys.executable, str(SCRIPT), "coordination", "status"], cwd=repo, capture_output=True, text=True, check=False
    )
    assert status.returncode == 0
    assert '"ignored_manifest": true' in status.stdout
    git(repo, "add", "-f", "loom/coordination.json")
    assert "without its configuration" in bash(repo, "git commit -m manifest").stderr
