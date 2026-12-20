"""POC — not production code, may be deleted.

Which bead a branch works on. One file per branch in <root>/.state/claims/, ignored by git,
so every worktree has its own claim and one session can drive several worktrees.

The hooks read this file and nothing else, so an edit is never slowed down by a bd call and
a claim does not lapse when bd's lease runs out. bd stays the work state: `claim` also runs
`bd update <id> --claim` when bd is on PATH.

Modes:
  bead   normal: a record with a failing acceptance command is open
  spike  mechanism-first probe: edits allowed without a record, commits of watched files are not
"""

from __future__ import annotations

import argparse
import hashlib
import tomllib
from pathlib import Path

from . import overrides
from .beads import acceptance_command, claim_in_bd, read_bead
from .chain import acceptance_is_none
from .chain import gaps as chain_gaps
from .common import LoomError, current_branch, dump_toml, now, sh
from .config import settings
from .coordination import binding, verify_record
from .evidence import load_record, open_record, record_path, save_record
from .trace import build


def state_dir(root: Path) -> Path:
    folder = root / ".state"
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.is_file():
        ignore.write_text("# local loom state: claims and hook memory, never committed\n*\n", encoding="utf-8")
    return folder


def _slug(branch: str) -> str:
    return branch.replace("/", "__") or "HEAD"


def claim_path(root: Path, branch: str) -> Path:
    return root / ".state" / "claims" / f"{_slug(branch)}.toml"


def seal_path(repo: Path, branch: str) -> Path:
    """Where `loom.py claim` keeps the digest of the claim file it wrote: inside the git dir,
    outside the loom root, so Edit/Write on <root>/.state/ cannot also produce it.

    Limit: a shell command on the same machine can still write both files. The seal stops an
    accidental or tool-written claim, not a deliberate forgery by someone with a shell.
    """
    git_dir = Path(sh(["git", "rev-parse", "--absolute-git-dir"], repo))
    return git_dir / "loom" / "claims" / f"{_slug(branch)}.sha256"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def current_claim(repo: Path, root: Path) -> dict | None:
    """The claim of this branch, only when `loom.py claim` wrote it (its seal matches)."""
    branch = current_branch(repo)
    path = claim_path(root, branch)
    if not path.is_file():
        return None
    data = path.read_bytes()
    seal = seal_path(repo, branch)
    if not seal.is_file() or seal.read_text(encoding="utf-8").strip() != _digest(data):
        return None  # hand-written or edited claim file: it unlocks nothing
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None


def write_claim(repo: Path, root: Path, claim: dict) -> Path:
    state_dir(root)
    path = claim_path(root, current_branch(repo))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_toml(claim), encoding="utf-8")
    seal = seal_path(repo, current_branch(repo))
    seal.parent.mkdir(parents=True, exist_ok=True)
    seal.write_text(_digest(path.read_bytes()) + "\n", encoding="utf-8")
    return path


def release(repo: Path, root: Path, bead: str) -> bool:
    claim = current_claim(repo, root)
    if claim and claim.get("bead") == bead:
        claim_path(root, current_branch(repo)).unlink()
        seal_path(repo, current_branch(repo)).unlink(missing_ok=True)
        return True
    return False


def claim_gate(repo: Path, root: Path, args: argparse.Namespace, beads: dict[str, dict]) -> str:
    """Refuse a bead-mode claim on an incomplete chain.

    Gated: every bead of a type in bead_types (epics never), the claimed one and each --beads
    id. An active branch or all override lets the claim through and is recorded in the claim;
    a paths override never matches a claim. Returns the override note, or "".
    """
    types = settings(repo).bead_types
    graph = build(repo, root)
    problems: list[str] = []
    for bead_id, bead in beads.items():
        if not args.run and acceptance_is_none(bead):
            problems.append(
                f"{bead_id} has no acceptance (empty, none or n/a): "
                f"`bd update {bead_id} --acceptance '<result> (`<command>`)'`"
            )
        if bead.get("issue_type") == "epic" or bead.get("issue_type") not in types:
            continue
        verdict = chain_gaps(repo, root, bead_id, bead, graph)
        problems += verdict.gaps
        for note in verdict.notes:
            print(f"loom: {note}")
    if not problems:
        return ""
    override = overrides.matching(root, None, current_branch(repo))
    if override:
        print(f"loom: claim allowed by {override.describe()} despite: {problems[0]}")
        return override.describe()
    raise LoomError("claim refused, the chain is incomplete:\n  " + "\n  ".join(problems))


def reset_close_count(record: dict) -> None:
    """A resumed parked bead gets its two closes back: `[close] runs` and `[pace] closes` to 0."""
    record["close"] = {"runs": 0}
    if isinstance(record.get("pace"), dict):
        record["pace"]["closes"] = 0


def mark_resumed(record: dict) -> None:
    """Mark a resumed parked record that was closed before, so `amend` may reopen it.

    Only a record with an `[after]` gets `[resumed] at`: a record parked before its first
    close is open anyway. The next close or amend drops the table again.
    """
    if "after" in record:
        record["resumed"] = {"at": now()}


def worktree_hint(repo: Path, root: Path, bead: str) -> list[str]:
    """A note, never a refusal, when this checkout already holds a claim for another bead.

    Claim files live in the checkout's own `<root>/.state/claims/`, so each one was made here.
    Two beads in one checkout share its files, and the verifier then sees the other bead's
    edits as another writer. The note names the command that gives the new bead its own
    worktree; creating it stays outside loom.
    """
    branch = current_branch(repo)
    here = current_claim(repo, root)
    lines = []
    if here and here.get("bead") != bead:
        lines.append(f"loom: note: {branch} holds the claim for {here['bead']}; this claim replaces it.")
    others = []
    git_dir = seal_path(repo, branch).parent
    for path in sorted((root / ".state" / "claims").glob("*.toml")):
        if path.name.casefold() == claim_path(root, branch).name.casefold():
            continue  # this branch, in any letter case
        seal = git_dir / f"{path.stem}.sha256"
        try:
            data = path.read_bytes()
            if not seal.is_file() or seal.read_text(encoding="utf-8").strip() != _digest(data):
                continue  # not written by `loom.py claim`, or edited since: not a claim
            other = tomllib.loads(data.decode("utf-8")).get("bead")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError):
            continue
        if isinstance(other, str) and other and other != bead:
            others.append(other)
    if others:
        lines.append(f"loom: note: this checkout also holds the claim for {', '.join(sorted(set(others)))}.")
    if lines:
        lines.append(f"  to keep the beads apart: git worktree add .claude/worktrees/{bead} -b bead/{bead}")
    return lines


def cmd_claim(args: argparse.Namespace, repo: Path, root: Path) -> int:
    pin = binding(repo, root)
    bead = read_bead(repo, args.bead, root)
    extra = [b.strip() for b in (args.beads or "").split(",") if b.strip() and b.strip() != args.bead]
    for other in extra:
        read_bead(repo, other, root)
    mode = "spike" if args.spike else "bead"
    run = args.run or acceptance_command(bead)
    gate_note = ""
    if mode == "bead":
        gate_note = claim_gate(repo, root, args, {args.bead: bead, **{b: read_bead(repo, b, root) for b in extra}})
    if mode == "bead":
        path = record_path(root, args.bead)
        if path.is_file():
            record = load_record(root, args.bead)
            verify_record(repo, root, record)
            if record.pop("park", None) is not None:
                reset_close_count(record)
                mark_resumed(record)
                save_record(root, record)
                print(f"resumed parked record for {args.bead}")
        else:
            if not run:
                raise LoomError(
                    f"{args.bead} has no acceptance command. Set one first:\n"
                    f"  bd update {args.bead} --acceptance '<result> (`<command>`)'\n"
                    f"or pass --run '<command>'. For a mechanism-first probe use --spike."
                )
            code = open_record(repo, root, args.bead, run, args.neighbour or "", args.predict, args.expect_pass)
            if code != 0:
                return code
    note = claim_in_bd(repo, args.bead) if not args.no_bd else "bd claim skipped (--no-bd)"
    claim = {
        "bead": args.bead,
        "title": bead.get("title", ""),
        "mode": mode,
        "acceptance": run,
        "beads": [args.bead, *extra],
        "branch": current_branch(repo),
        "at": now(),
    }
    if pin is not None:
        claim["coordination"] = pin
    verify_record(repo, root, claim)
    if gate_note:
        claim["override"] = gate_note
    hint = worktree_hint(repo, root, args.bead)  # before write_claim, which replaces this branch's claim
    write_claim(repo, root, claim)
    print(f"claimed {args.bead} ({mode}) on {claim['branch']}; {note}")
    for line in hint:
        print(line)
    if mode == "spike":
        print(
            "spike: edits under watch are allowed, commits of watched files are not. "
            f"Turn it into a bead with /loom:loom-claim {args.bead} once the mechanism is known."
        )
    return 0


def cmd_release(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if release(repo, root, args.bead):
        print(f"released the claim on {args.bead}")
        return 0
    raise LoomError(f"{args.bead} is not the claimed bead on {current_branch(repo)}")
