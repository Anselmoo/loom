"""POC — not production code, may be deleted.

Post-mortems: <root>/postmortems/PM-NNN.md, one field per line. `pm check` is a CI gate.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

PM_FIELDS = (
    "trigger",
    "beads",
    "window days",
    "observation",
    "finding",
    "decision at fault",
    "change",
    "falsified if",
)


def pm_folder(root: Path) -> Path:
    return root / "postmortems"


def cmd_pm_new(args: argparse.Namespace, repo: Path, root: Path) -> int:
    folder = pm_folder(root)
    folder.mkdir(parents=True, exist_ok=True)
    numbers = [int(m.group(1)) for p in folder.glob("PM-*.md") if (m := re.match(r"PM-(\d+)", p.name))]
    pm_id = f"PM-{max(numbers, default=0) + 1:03d}"
    values = dict.fromkeys(PM_FIELDS, "")
    values.update({"trigger": args.trigger, "beads": args.beads, "observation": args.observation or ""})
    body = [f"## {pm_id} — {dt.date.today().isoformat()}"]
    body += [f"- {key}: {value}" for key, value in values.items()]
    path = folder / f"{pm_id}.md"
    path.write_text("\n".join(body) + "\n", encoding="utf-8")
    print("fill every field: `change` names a gate, test or STANDARD line")
    print(f"open: {path.relative_to(repo).as_posix()}")
    return 0


def parse_pm(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"- ([a-z ]+):\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip()
    return fields


def cmd_pm_check(args: argparse.Namespace, repo: Path, root: Path) -> int:
    failed = 0
    for path in sorted(pm_folder(root).glob("PM-*.md")):
        fields = parse_pm(path)
        empty = [f for f in PM_FIELDS if not fields.get(f)]
        if empty:
            failed += 1
            print(f"{path.relative_to(repo)}: empty field(s): {', '.join(empty)}")
    if not failed:
        print("loom pm check: every post-mortem is complete")
    return 1 if failed else 0
