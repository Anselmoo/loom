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


CONTROLLED = (
    "decision",
    "answers",
    "rejected alternatives",
    "reason",
    "door",
    "reversal condition",
    "parents",
    "research",
    "data",
)
FIELD = re.compile(r"^- ([a-z ]+):")
BASIS = re.compile(r"^## Basis\s*$")
V2 = "v2:"


def field_lines(block: str, field: str) -> list[str]:
    return [line.rstrip() for line in block.splitlines() if (m := FIELD.match(line)) and m[1] == field]


def research_path(block: str) -> str | None:
    """The repo-relative research file a D-entry names in `- research:`, if any."""
    lines = field_lines(block, "research")
    return lines[0].split(":", 1)[1].strip() or None if lines else None


def basis(repo: Path, rel: str) -> str | None:
    """The `## Basis` section of a research file: controlled text. None when the file or section is missing.

    Everything after the next `## ` heading, `## Notes` included, is living text and not returned.
    """
    try:
        lines = (repo / rel).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    start = next((n for n, line in enumerate(lines) if BASIS.match(line)), None)
    if start is None:
        return None
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    return "\n".join(lines[start + 1 : end]).strip()


def controlled_digest(repo: Path, block: str) -> str:
    """Hash what the decision rests on: its controlled fields and the research Basis.

    A `- note:` line, other prose, the mode and the research Notes are living text and are left out,
    so a typo fix or a new note never reopens a confirmation.
    """
    lines = [line for field in CONTROLLED for line in field_lines(block, field)]
    rel = research_path(block)
    if rel is not None:
        lines.append(f"basis: {basis(repo, rel)}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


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
    if marker and marker[1].startswith(V2):
        return marker[1] != V2 + controlled_digest(repo, block)
    if marker:  # a bare-hex hash from before v2 keeps its whole-entry meaning
        return marker[1] != digest(block)
    return _legacy_changed(repo, path, d_id, block)


QUOTED = re.compile(r"^- (?:decision|door|reversal condition|review|research|data):")
MISSING = {"door": "- door: (missing: counts as one-way)", "reversal condition": "- reversal condition: (missing)"}


def quoted_lines(block: str) -> list[str]:
    """The entry lines a confirmation question shows unchanged: decision, door, reversal, every review.

    A missing door or reversal condition is shown as missing, so the owner sees the gap
    instead of a summary that leaves it out.
    """
    lines = [line.rstrip() for line in block.splitlines() if QUOTED.match(line)]
    for field, placeholder in MISSING.items():
        if not any(line.startswith(f"- {field}:") for line in lines):
            lines.append(placeholder)
    return lines


def question_text(d_id: str, block: str, repo: Path | None = None) -> str:
    """The confirmation question for one D-entry, built from the entry and its research Basis only."""
    lines = [f"Confirm {d_id} as written below?", *quoted_lines(block)]
    rel = research_path(block)
    if rel is not None and repo is not None:
        found = basis(repo, rel)
        lines += [f"Basis from {rel}:", *(found.splitlines() if found else ["(missing: no `## Basis` section)"])]
    return "\n".join(lines) + "\n"


def question_path(root: Path, d_id: str) -> Path:
    return root / ".state" / "questions" / f"{d_id}.txt"


def _entry(root: Path, d_id: str) -> tuple[Path, str, str]:
    """The one decision file holding `d_id`, its content and the entry's block."""
    matches = []
    for path in sorted((root / "decisions").glob("*.md")):
        content = path.read_text(encoding="utf-8")
        headings = sum(1 for line in content.splitlines() if (h := HEADER.match(line)) and h[1] == d_id)
        if headings:
            matches += [(path, content, blocks(content)[d_id])] * headings
    if len(matches) != 1:
        raise LoomError(f"{d_id}: expected exactly one D-entry, found {len(matches)}; keep one heading per id")
    return matches[0]


def cmd_question(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Print the confirmation question and keep it, so confirm can check it against the entry."""
    from .claims import state_dir

    if configuration(repo) is not None:
        raise LoomError("ask and confirm the decision in the coordination source repository, then sync")
    _, _, block = _entry(root, args.decision)
    text = question_text(args.decision, block, repo)
    state_dir(root)
    path = question_path(root, args.decision)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def _question_refusal(repo: Path, root: Path, d_id: str, block: str) -> str | None:
    """Why confirm must refuse: no question was generated, or the entry changed since."""
    path = question_path(root, d_id)
    ask = f"run `loom.py decision-question {d_id}`, show its text to the owner unchanged, then confirm"
    if not path.is_file():
        return f"{d_id}: no confirmation question was generated; {ask}"
    shown = path.read_text(encoding="utf-8").splitlines()
    current = question_text(d_id, block, repo).splitlines()
    if shown != current:
        new = [line for line in current if line not in shown]
        differs = new[0] if new else "the quoted lines were reordered or removed"
        return f"{d_id} changed since its question was shown ({differs}); {ask}"
    return None


def cmd_confirm(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Record an explicit owner confirmation against the exact current D-entry."""
    if configuration(repo) is not None:
        raise LoomError("confirm the decision in the coordination source repository, then sync")
    who = args.by.strip()
    owner = settings(repo).owner
    if not who or "\n" in who or "\r" in who or (owner and owner != who):
        raise LoomError("decision confirmation requires the configured owner's name")
    path, content, block = _entry(root, args.decision)
    refusal = _question_refusal(repo, root, args.decision, block)
    if refusal:
        raise LoomError(refusal)
    body = "\n".join(line for line in block.splitlines() if not (REVIEW_HASH.match(line) or MODE.match(line))).rstrip()
    body += f"\n- mode: confirmed ({who})"
    updated = f"{body}\n- review hash: {V2}{controlled_digest(repo, body)}"
    if content.count(block) != 1:
        raise LoomError(f"{args.decision}: cannot locate the entry in {path.name} unchanged; nothing written")
    raw = path.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in raw else "\n"  # keep the file's line endings, sibling entries included
    path.write_bytes(content.replace(block, updated, 1).replace("\n", eol).encode("utf-8"))
    question_path(root, args.decision).unlink(missing_ok=True)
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
