"""Test the Codex hook transport and recovery without starting a model session."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from conftest import git, loom

from loomlib.claims import current_claim
from loomlib.resume import checkpoint_path, inspect_resume

SCRIPT = Path(__file__).resolve().parents[1] / "loom_codex.py"


def codex_hook(repo: Path, event: str, **payload: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), event],
        cwd=repo,
        input=json.dumps({"cwd": str(repo), **payload}),
        capture_output=True,
        text=True,
        check=False,
    )


def configure(repo: Path) -> None:
    (repo / ".loom.toml").write_text('enforce = "block"\nwatch = ["src/"]\n')


def test_codex_patch_refuses_unclaimed_watched_path(repo: Path) -> None:
    configure(repo)
    result = codex_hook(
        repo,
        "pre-tool-use",
        tool_name="apply_patch",
        tool_input={"command": "*** Begin Patch\n*** Update File: docs/x.md\n*** Move to: src/moved.md\n*** End Patch"},
    )
    assert result.returncode == 2
    assert "src/moved.md" in result.stderr
    assert "no bead is claimed" in result.stderr


def test_codex_patch_allows_claim_and_checks_each_path(repo: Path) -> None:
    configure(repo)
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    result = codex_hook(
        repo,
        "pre-tool-use",
        tool_name="apply_patch",
        tool_input={"command": "*** Begin Patch\n*** Add File: src/new.txt\n+hi\n*** End Patch"},
    )
    assert result.returncode == 0
    assert (
        codex_hook(
            repo,
            "pre-tool-use",
            tool_name="apply_patch",
            tool_input={
                "command": "*** Begin Patch\n*** Add File: src/new.txt\n*** Add File: .git/forged\n*** End Patch"
            },
        ).returncode
        == 2
    )


def test_codex_session_start_provides_json_context(repo: Path) -> None:
    configure(repo)
    result = codex_hook(repo, "session-start")
    assert result.returncode == 0
    assert "Loom recovery" in json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_interruption_checkpoint_preserves_open_record(repo: Path) -> None:
    configure(repo)
    root = repo / "loom"
    assert loom.main(["claim", "tl-b1n.1", "--no-bd"]) == 0
    path = root / "evidence/tl-b1n.1/record.toml"
    before = path.read_bytes()
    assert codex_hook(repo, "interrupt").returncode == 0
    state = inspect_resume(repo, root)
    checkpoint = json.loads(checkpoint_path(root, state["branch"]).read_text())
    assert checkpoint["event"] == "interrupt"
    assert state["phase"] == "building"
    assert "acceptance" not in checkpoint
    assert path.read_bytes() == before
    assert current_claim(repo, root)
    (repo / "src/feature.txt").write_text("done")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    assert inspect_resume(repo, root)["phase"] == "review"
    (repo / "src/feature.txt").write_text("changed after close")
    assert inspect_resume(repo, root)["phase"] == "stale"


def test_resume_never_reruns_acceptance(repo: Path) -> None:
    configure(repo)
    marker = repo / "ran"
    assert loom.main(["claim", "tl-b1n.1", "--run", "touch ran; false", "--no-bd"]) == 0
    marker.unlink()
    assert loom.main(["checkpoint"]) == 0
    assert loom.main(["resume", "--json"]) == 0
    assert not marker.exists()


def test_resume_sealed_after_evidence_commit(repo: Path) -> None:
    configure(repo)
    root = repo / "loom"
    bead = "tl-b1n.1"
    assert loom.main(["claim", bead, "--no-bd"]) == 0
    (repo / "src/feature.txt").write_text("done")
    assert loom.main(["close", bead]) == 0
    report = repo / "verifier.md"
    report.write_text("PASS (test fixture)\n")
    assert loom.main(["verdict", bead, "PASS", "--report", str(report)]) == 0
    git(repo, "add", "src/feature.txt", ".loom.toml")
    git(repo, "commit", "-qm", "feat: implementation")
    assert loom.main(["seal", bead]) == 0
    git(repo, "add", f"loom/evidence/{bead}")
    git(repo, "commit", "-qm", "docs: sealed evidence")
    assert inspect_resume(repo, root)["phase"] == "sealed"
    (repo / "src/base.txt").write_text("unrelated change after seal")
    assert inspect_resume(repo, root)["phase"] == "stale"
