"""Recover an interrupted bead without replaying tests, changing a claim or inventing evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .claims import current_claim, state_dir
from .common import current_branch, head, now
from .evidence import after_passes, fingerprint, judges_current_close, problems_of, try_record


def checkpoint_path(root: Path, branch: str) -> Path:
    slug = hashlib.sha256(branch.encode()).hexdigest()
    return root / ".state" / "checkpoints" / f"{slug}.json"


def inspect_resume(repo: Path, root: Path) -> dict:
    branch = current_branch(repo)
    claim = current_claim(repo, root)
    result = {
        "branch": branch,
        "head": head(repo),
        "bead": "",
        "phase": "unclaimed",
        "next": "Inspect loom status and select a bead; do not fabricate a claim.",
    }
    if not claim:
        return result
    bead = str(claim["bead"])
    result["bead"] = bead
    record = try_record(root, bead)
    after = (record or {}).get("after", {})
    verdict = (record or {}).get("verdict", {})
    if claim.get("mode") == "spike":
        phase, action = "spike", "Continue the probe; convert it to a bead before committing watched files."
    elif not record or "park" in record:
        phase, action = "needs-claim", f"Inspect the existing record, then explicitly claim {bead}."
    elif (
        record.get("before", {}).get("sha")
        and subprocess.run(
            ["git", "merge-base", "--is-ancestor", record["before"]["sha"], "HEAD"],
            cwd=repo,
            capture_output=True,
            check=False,
        ).returncode
    ):
        phase, action = "review-base", "Claim base is no longer an ancestor; inspect history before resuming."
    elif not after or not after_passes(record):
        phase, action = "building", f"Inspect the diff and recorded acceptance; continue {bead}, then close it."
    elif (
        after.get("fingerprint") is not None
        and fingerprint(repo, after.get("actual_files", [])) != after["fingerprint"]
    ):
        phase, action = "stale", f"The tree changed after close; inspect the diff before closing {bead} again."
    elif (
        after.get("sealed_at")
        and not problems_of(record, repo, root, require_verdict=False)
        and subprocess.run(
            ["git", "merge-base", "--is-ancestor", after["sha"], "HEAD"],
            cwd=repo,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    ):
        phase, action = "sealed", f"Inspect the sealed evidence for {bead}; finish the tracker/merge workflow."
    elif after.get("sealed_at"):
        phase, action = "stale", f"The sealed state of {bead} no longer matches Git; inspect before resuming."
    elif not verdict or not judges_current_close(verdict, after):
        phase, action = "review", f"Review the existing close of {bead}; do not rerun close merely to resume."
    elif verdict.get("value") == "BLOCKING":
        phase, action = "blocked-review", f"Read the verifier findings for {bead}; fix or park under the close rules."
    else:
        phase, action = "commit-seal", f"Check what was proven, commit the exact files, then seal {bead}."
    result.update(phase=phase, next=action)
    return result


def write_checkpoint(repo: Path, root: Path, event: str) -> Path | None:
    """Store only identifiers and phase, never commands, output, or credentials."""
    status = inspect_resume(repo, root)
    if not status["bead"]:
        return None
    state_dir(root)
    path = checkpoint_path(root, status["branch"])
    path.parent.mkdir(parents=True, exist_ok=True)
    status.update(at=now(), event=event)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        json.dump(status, tmp, indent=2)
        tmp.write("\n")
    os.replace(tmp.name, path)
    return path


def cmd_checkpoint(args: argparse.Namespace, repo: Path, root: Path) -> int:
    path = write_checkpoint(repo, root, "manual")
    print(f"checkpoint: {path}" if path else "no active claim to checkpoint")
    return 0


def cmd_resume(args: argparse.Namespace, repo: Path, root: Path) -> int:
    status = inspect_resume(repo, root)
    path = checkpoint_path(root, status["branch"])
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if old.get("bead") == status["bead"]:
                status["checkpoint_at"] = old.get("at", "")
                status["interrupted_at_head"] = old.get("head", "")
        except (OSError, ValueError):
            status["checkpoint_warning"] = "Unreadable checkpoint; inspect live evidence instead."
    if args.json:
        print(json.dumps(status, indent=2))
    else:
        print(f"resume: {status['branch']} · {status['bead'] or 'no claim'} · {status['phase']}")
        print(f"next: {status['next']}")
    return 0
