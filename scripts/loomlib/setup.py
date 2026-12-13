"""POC — not production code, may be deleted.

`loom.py setup`: make a repo ready for loom without overwriting anything.
CLAUDE.md and AGENTS.md get a loom section appended when they lack it (created when missing);
`.beads/PRIME.md` is written only when bd is the tracker and the file does not exist yet.
`bd init --skip-agents --skip-hooks` is recommended only when the tracker resolves to bd.
`--statusline` only prints the settings.json snippet for `loom.py statusline`;
it never edits the user's settings file.
"""

from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path

from .beads import tracker

MARK = "loom governs this repo; its commands win over bd's session protocol."
SECTION = f"""
## loom

{MARK}

- Claim work with `/loom:loom-claim <id>` (never `bd update --claim`).
- Close finished work only with `/loom:loom-close <id>` (never `bd close`); park it with
  `/loom:loom-close park <id> <reason>`.
- Create beads with `loom.py bead new` and a `--spec-id REQ-..` and an `--acceptance` command.
"""
PRIME = f"""# Beads workflow context (loom repo)

> {MARK}

- Start of work: `/loom:loom-status`, then `/loom:loom-claim <id>` (never `bd update --claim`).
- End of work: `/loom:loom-close <id>` (never `bd close`).
- No push without the owner.
"""


def merge_section(path: Path) -> str:
    """Append the loom section unless the file already carries it; never rewrite what is there."""
    if not path.is_file():
        path.write_text(SECTION.lstrip(), encoding="utf-8")
        return f"wrote {path.name}"
    text = path.read_text(encoding="utf-8")
    if MARK in text:
        return f"{path.name} already names loom"
    path.write_text(text.rstrip("\n") + "\n" + SECTION, encoding="utf-8")
    return f"appended the loom section to {path.name}"


def statusline_snippet() -> str:
    """The settings.json entry for `loom.py statusline`, with this checkout's absolute script path."""
    script = shlex.quote(str(Path(__file__).resolve().parents[1] / "loom.py"))
    entry = {"statusLine": {"type": "command", "command": f"python3 {script} statusline", "refreshInterval": 10}}
    return json.dumps(entry, indent=2)


def cmd_setup(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if getattr(args, "statusline", False):
        print(statusline_snippet())
        print(
            "Add this to ~/.claude/settings.json yourself: a plugin cannot ship a statusLine "
            "(https://code.claude.com/docs/en/statusline), and ${CLAUDE_PLUGIN_ROOT} does not expand "
            "there, hence the absolute path."
        )
        return 0
    for name in ("CLAUDE.md", "AGENTS.md"):
        print(merge_section(repo / name))
    if tracker(repo) == "bd":
        if not (repo / ".beads").is_dir():
            print("tracker bd: run `bd init --skip-agents --skip-hooks` (loom writes the agent files)")
        else:
            prime = repo / ".beads" / "PRIME.md"
            if prime.exists():
                print(".beads/PRIME.md exists, left as is")
            else:
                prime.write_text(PRIME, encoding="utf-8")
                print("wrote .beads/PRIME.md")
    else:
        print(f"tracker file: beads live in {root.name}/work/store.jsonl; no bd needed")
    return 0
