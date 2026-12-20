"""Content-bound decision reviews and a read-only verifier tree snapshot."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from .common import LoomError, blob_of
from .config import settings
from .coordination import configuration

HEADER = re.compile(r"^#{2,3} (D-\d+)\b")
REVIEW_HASH = re.compile(r"^- review hash:.*$")
MODE = re.compile(r"^- mode:.*$")
CONFIRM_FIELD = re.compile(r"^- (?:mode|decided by|status):.*$")
DIGEST = re.compile(r"^- review hash:\s*(\S+)\s*$", re.MULTILINE)


def blocks(text: str) -> dict[str, str]:
    """Split a decision file at its D-entry headings without discarding prose."""
    found: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        heading = HEADER.match(line)
        if heading:
            current = found.setdefault(heading[1], [])
        if current is not None:
            current.append(line)
    return {key: "\n".join(lines).rstrip() for key, lines in found.items()}


def digest(block: str) -> str:
    """Hash all reviewed text, excluding the self-referential hash field."""
    body = "\n".join(line for line in block.splitlines() if not REVIEW_HASH.match(line)).rstrip()
    return hashlib.sha256(body.encode()).hexdigest()


def legacy_content(block: str) -> tuple[list[str], list[str]]:
    """Legacy records had no content hash; field ordering alone was not a new decision."""
    fields = [line for line in block.splitlines() if line.startswith("- ") and not REVIEW_HASH.match(line)]
    prose = [line for line in block.splitlines() if not line.startswith("- ")]
    return sorted(fields), prose


def confirmation(block: str) -> tuple[str, ...]:
    return tuple(line for line in block.splitlines() if CONFIRM_FIELD.match(line))


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)


def _legacy_changed(repo: Path, path: Path, d_id: str, block: str) -> bool:
    """Detect amendments to a legacy confirmation, including already committed amendments.

    A change to the confirmation metadata starts a new confirmation epoch.
    Explicit content hashes replace this compatibility check for new confirmations.
    """
    try:
        relative = path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return False
    history = _run(repo, "log", "--format=%H", "--", relative)
    if history.returncode:
        return False
    for sha in history.stdout.splitlines():
        old = _run(repo, "show", f"{sha}:{relative}")
        prior = blocks(old.stdout).get(d_id) if old.returncode == 0 else None
        if prior is None or confirmation(prior) != confirmation(block):
            break
        if legacy_content(prior) != legacy_content(block):
            return True
    return False


def review_open(repo: Path, path: Path, d_id: str, block: str) -> bool:
    marker = DIGEST.search(block)
    if marker:
        return marker[1] != digest(block)
    return _legacy_changed(repo, path, d_id, block)


def cmd_confirm(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Record an explicit owner confirmation against the exact current D-entry."""
    if configuration(repo) is not None:
        raise LoomError("confirm the decision in the coordination source repository, then sync")
    who = args.by.strip()
    owner = settings(repo).owner
    if not who or "\n" in who or "\r" in who or (owner and owner != who):
        raise LoomError("decision confirmation requires the configured owner's name")
    matches = []
    for path in sorted((root / "decisions").glob("*.md")):
        content = path.read_text(encoding="utf-8")
        block = blocks(content).get(args.decision)
        if block:
            matches.append((path, content, block))
    if len(matches) != 1:
        raise LoomError(f"{args.decision}: expected exactly one D-entry, found {len(matches)}")
    path, content, block = matches[0]
    body = "\n".join(line for line in block.splitlines() if not (REVIEW_HASH.match(line) or MODE.match(line))).rstrip()
    body += f"\n- mode: confirmed ({who})"
    updated = f"{body}\n- review hash: {digest(body)}"
    path.write_text(content.replace(block, updated, 1), encoding="utf-8")
    print(f"confirmed {args.decision} by {who}; review hash written")
    return 0


def tree_snapshot(repo: Path) -> dict:
    """Hash changed paths and their index/worktree contents without writing anything."""
    changes: set[str] = set()
    for args in (
        ("diff", "--name-only", "-z", "HEAD"),
        ("diff", "--cached", "--name-only", "-z"),
        ("ls-files", "--others", "--exclude-standard", "-z"),
    ):
        result = _run(repo, *args)
        if result.returncode:
            raise LoomError(f"cannot capture verifier tree: {result.stderr.strip()}")
        changes.update(path for path in result.stdout.split("\0") if path)
    return {
        "head": _run(repo, "rev-parse", "HEAD").stdout.strip(),
        "files": {
            path: {
                "index": _run(repo, "ls-files", "-s", "--", path).stdout,
                "worktree": blob_of(repo, path),
            }
            for path in sorted(changes)
        },
    }


def cmd_snapshot(args: argparse.Namespace, repo: Path, root: Path) -> int:
    print(json.dumps(tree_snapshot(repo), sort_keys=True))
    return 0


def cmd_snapshot_compare(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """A changed snapshot invalidates the review, not the bead's evidence."""
    before = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    after = tree_snapshot(repo)
    if before == after:
        print("tree unchanged")
        return 0
    old, new = before.get("files", {}), after["files"]
    paths = sorted(path for path in old.keys() | new.keys() if old.get(path) != new.get(path))
    if before.get("head") != after["head"]:
        # a writer who committed leaves a clean tree: name what the new commits changed
        moved = _run(repo, "diff", "--name-only", "--no-renames", "-z", str(before.get("head")), after["head"])
        if moved.returncode == 0:
            committed = [p for p in moved.stdout.split("\0") if p]
            paths = ["HEAD", *sorted(set(committed) - set(paths)), *paths]
        else:  # the snapshot's commit is gone, e.g. after a rewrite: say so instead of guessing
            paths = ["HEAD (committed paths unavailable: snapshot commit not found)", *paths]
    print("review interrupted: tree changed; another writer may be active: " + ", ".join(paths))
    return 2
