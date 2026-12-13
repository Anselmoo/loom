"""POC — not production code, may be deleted.

Logged overrides in <root>/overrides.toml. The file is committed: an override is a decision
a person made, with who, why and until when, scoped to paths, a branch, or explicitly all.

Expiry rule (fail closed):
  - `expires` is required. Missing or unreadable -> the entry is invalid and never active.
  - A date without a time ("2026-12-12") lasts to the end of that day, UTC.
  - A time without a zone is read as UTC.
Invalid and expired entries stay in the file and are listed by status, so nothing is silent.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .common import LoomError, dump_toml, now


@dataclass(frozen=True)
class Override:
    who: str
    why: str
    expires: str
    paths: tuple[str, ...]
    branch: str
    scope: str

    def expiry(self) -> dt.datetime | None:
        return parse_expiry(self.expires)

    def active(self, at: dt.datetime) -> bool:
        end = self.expiry()
        return end is not None and at < end

    def covers(self, rel_path: str | None, branch: str) -> bool:
        if self.branch and not fnmatch.fnmatch(branch, self.branch):
            return False
        if self.paths:
            return rel_path is not None and any(
                rel_path.startswith(p) or fnmatch.fnmatch(rel_path, p) for p in self.paths
            )
        return bool(self.branch) or self.scope == "all"

    def describe(self) -> str:
        where = ", ".join(self.paths) or (f"branch {self.branch}" if self.branch else "everything")
        return f"{where} — {self.who}: {self.why} (until {self.expires})"


def parse_expiry(text: str) -> dt.datetime | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        if len(text) == 10:
            day = dt.date.fromisoformat(text)
            return dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), tzinfo=dt.UTC)
        moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.UTC)


def overrides_path(root: Path) -> Path:
    return root / "overrides.toml"


def load(root: Path) -> list[Override]:
    path = overrides_path(root)
    if not path.is_file():
        return []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        return []
    found = []
    for item in data.get("override", []):
        found.append(
            Override(
                who=str(item.get("who", "")),
                why=str(item.get("why", "")),
                expires=str(item.get("expires", "")),
                paths=tuple(str(p) for p in item.get("paths", [])),
                branch=str(item.get("branch", "")),
                scope=str(item.get("scope", "")),
            )
        )
    return found


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def matching(root: Path, rel_path: str | None, branch: str, at: dt.datetime | None = None) -> Override | None:
    at = at or utcnow()
    for entry in load(root):
        if entry.active(at) and entry.who and entry.why and entry.covers(rel_path, branch):
            return entry
    return None


def cmd_override(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if not (args.paths or args.branch or args.all):
        raise LoomError("scope the override: --paths P [P ...], --branch NAME, or --all")
    if bool(args.expires) == bool(args.hours):
        raise LoomError("give exactly one of --expires <ISO date or time> or --hours <N>")
    if args.hours:
        expires = (utcnow() + dt.timedelta(hours=args.hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        expires = args.expires
    end = parse_expiry(expires)
    if end is None:
        raise LoomError(f"cannot read --expires {expires!r}; use 2026-12-12 or 2026-12-12T18:00Z")
    if end <= utcnow():
        raise LoomError(f"--expires {expires} is in the past")
    entry = {"who": args.who, "why": args.why, "expires": expires, "created": now()}
    if args.paths:
        entry["paths"] = args.paths
    if args.branch:
        entry["branch"] = args.branch
    if args.all:
        entry["scope"] = "all"
    path = overrides_path(root)
    existing = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    items = existing.get("override", []) + [entry]
    root.mkdir(parents=True, exist_ok=True)
    header = "# Logged overrides of the loom guard. Written by `loom.py override`; commit this file.\n"
    path.write_text(header + dump_toml({"override": items}), encoding="utf-8")
    print(f"override recorded in {path.relative_to(repo)} until {expires}; status lists it")
    return 0
