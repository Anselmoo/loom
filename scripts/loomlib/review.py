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
SUPERSEDED = re.compile(r"^- superseded by:.*$")  # a pointer, not decision text: adding it reopens nothing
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
    """Hash all reviewed text, excluding the self-referential hash field and the `superseded by:` pointer."""
    kept = (line for line in block.splitlines() if not (REVIEW_HASH.match(line) or SUPERSEDED.match(line)))
    body = "\n".join(kept).rstrip()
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
    "review",  # an objection and how it was settled: dropping or flipping one reopens the confirmation
)
FIELD = re.compile(r"^- ([a-z][a-z -]*):")  # the same field names `trace.parse_blocks` reads, stripped
HEADING = re.compile(r"^ {0,3}##(?:\s|$)")  # a level-two heading in CommonMark: up to three leading spaces
BASIS = re.compile(r"^ {0,3}## Basis\s*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
V2 = "v2:"


def fields(block: str) -> list[tuple[str, str]]:
    """Every `- key: value` line of a block with its indented continuation lines, as (key, text)."""
    found: list[tuple[str, list[str]]] = []
    for line in block.splitlines():
        match = FIELD.match(line)
        if match:
            found.append((match[1].strip(), [line.rstrip()]))
        elif found and line[:1].isspace() and line.strip():
            found[-1][1].append(line.rstrip())  # a continuation belongs to the field above
        else:
            found.append(("", []))  # prose or a blank line ends a continuation
    return [(key, "\n".join(text)) for key, text in found if key]


def field_lines(block: str, field: str) -> list[str]:
    return [text for key, text in fields(block) if key == field]


def one_way_door(door: str) -> bool:
    """only `two-way` or `two-way (why)` is two-way; any other door, `two-way, unless ..` too, is one-way."""
    return re.fullmatch(r"two-way(\s*\(.*\))?", door.strip().lower()) is None


UNMEASURED = re.compile(r"^(not measured\b.*|<.*>.*)?$", re.IGNORECASE)
NONE_REASON = re.compile(r"^none:\s*\S", re.IGNORECASE)


def unmeasured(text: str) -> str | None:
    """Why a research Basis is still a hypothesis, or None when every `measured:` line holds a result.

    A result is any other text; `none: <reason>` stands for a question with nothing to measure,
    and the reason is quoted to the owner. "not measured", an empty line, the template's
    `<result>` placeholder, a bare `none:` and a Basis without any `measured:` line are hypotheses.
    """
    values = [line.split(":", 1)[1].strip() for line in field_lines(text, "measured")]
    if not values:
        return "its Basis has no `measured:` line"
    for value in values:
        first = value.splitlines()[0].strip() if value else ""
        if first.lower().startswith("none:") and not NONE_REASON.match(first):
            return "`measured: none:` gives no reason"
        if UNMEASURED.match(first):
            return f"`measured: {first}` is a hypothesis, not a result" if first else "a `measured:` line is empty"
    return None


def research_gap(root: Path, block: str, door: str) -> str | None:
    """Why a one-way D-entry's research does not hold yet; None for a two-way door or when it holds.

    A one-way or unknown door needs at least one research file, each with a single Basis whose
    `measured:` lines hold results. A missing file or Basis is reported as `research-missing`
    elsewhere, so it is skipped here.
    """
    if not one_way_door(door):
        return None
    paths = research_paths(block)
    if not paths:
        return "a one-way decision names no research file (`- research: research/Q-NN.md`)"
    for rel in paths:
        found = basis(root, rel)
        why = unmeasured(found) if found is not None else None
        if why:
            return f"{rel}: {why}"
    return None


def research_paths(block: str) -> list[str]:
    """Every research file a D-entry names in a `- research:` line; each is quoted, hashed and checked."""
    return [text.splitlines()[0].split(":", 1)[1].strip() for text in field_lines(block, "research")]


def basis(root: Path, rel: str) -> str | None:
    """The one `## Basis` section of a research file under the loom root: controlled text.

    `rel` is relative to the loom root, so the same entry resolves in a coordination source
    (`projects/<p>/`) and in a product (`loom/`). None when the path leaves the root, the file is
    missing, or it holds no or more than one `## Basis`. After the next level-two heading,
    `## Notes` included, the text is living.
    """
    try:
        path = (root / rel).resolve()
        path.relative_to(root.resolve())  # `..`, an absolute path or a symlink out of the root
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    starts = [n for n, line in enumerate(lines) if BASIS.match(line)]
    if len(starts) != 1:
        return None
    end, fence = len(lines), None
    for n in range(starts[0] + 1, len(lines)):
        marker = FENCE.match(lines[n])
        if marker and (fence is None or marker[1][0] == fence[0] and len(marker[1]) >= len(fence)):
            fence = None if fence else marker[1]  # a heading inside a code fence is not a heading
        elif fence is None and HEADING.match(lines[n]):
            end = n
            break
    return "\n".join(lines[starts[0] + 1 : end]).strip()


def controlled_digest(root: Path, block: str) -> str:
    """Hash exactly the confirmation question: the controlled fields and every research Basis.

    Hashing the question itself keeps the hashed and the quoted text identical by construction.
    A `- note:` line, other prose, the mode and the research Notes are living text and are left out,
    so a typo fix or a new note never reopens a confirmation.
    """
    heading = HEADER.match(block.splitlines()[0]) if block else None
    shown = question_text(heading[1] if heading else "", block, root)
    return hashlib.sha256(shown.encode()).hexdigest()


def legacy_content(block: str) -> tuple[list[str], list[str]]:
    """Legacy records had no content hash; field ordering alone was not a new decision."""
    skipped = (REVIEW_HASH, SUPERSEDED)
    fields = [x for x in block.splitlines() if x.startswith("- ") and not any(rule.match(x) for rule in skipped)]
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


def review_open(repo: Path, root: Path, path: Path, d_id: str, block: str) -> bool:
    marker = DIGEST.search(block)
    if marker and marker[1].startswith(V2):
        return marker[1] != V2 + controlled_digest(root, block)
    if marker:  # a bare-hex hash from before v2 keeps its whole-entry meaning
        return marker[1] != digest(block)
    return _legacy_changed(repo, path, d_id, block)


QUOTED = CONTROLLED  # the question shows exactly what the hash covers
MISSING = {"door": "- door: (missing: counts as one-way)", "reversal condition": "- reversal condition: (missing)"}


def quoted_lines(block: str) -> list[str]:
    """The entry text a confirmation question shows unchanged: every hashed field and every review line.

    Everything the review hash covers is shown, so the owner never confirms text they did not see.
    A missing door or reversal condition is shown as missing instead of left out.
    """
    lines = [text for key, text in fields(block) if key in QUOTED]
    keys = {key for key, _ in fields(block)}
    lines += [placeholder for field, placeholder in MISSING.items() if field not in keys]
    return [line for text in lines for line in text.splitlines()]


def question_text(d_id: str, block: str, root: Path | None = None) -> str:
    """The confirmation question for one D-entry, built from the entry and its research Basis only."""
    lines = [f"Confirm {d_id} as written below?", *quoted_lines(block)]
    if root is None:
        return "\n".join(lines) + "\n"
    for rel in research_paths(block):
        found = basis(root, rel)
        lines += [f"Basis from {rel}:", *(found.splitlines() if found else ["(missing: no single `## Basis` section)"])]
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
    door = next((text.split(":", 1)[1].strip() for key, text in fields(block) if key == "door"), "")
    gap = research_gap(root, block, door)
    if gap:
        raise LoomError(
            f"{args.decision} rests on a hypothesis ({gap}); measure it with the research skill, "
            "or write `measured: none: <reason>`, before the owner is asked"
        )
    text = question_text(args.decision, block, root)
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
    current = question_text(d_id, block, root).splitlines()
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
    updated = f"{body}\n- review hash: {V2}{controlled_digest(root, body)}"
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
