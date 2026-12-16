#!/usr/bin/env python3
"""loom: claimed beads, evidence per bead, trace, post-mortems, and the hooks that enforce them.

POC — not production code, may be deleted.

Standard library only (Python 3.12+). Work state lives in beads (`bd`); loom keeps the proof
next to it in `<root>/` and enforces the chain through `loom.py guard <event>`. The code lives
in scripts/loomlib/; this file is the stable entry point the hooks, commands and CI call.
Run `loom.py --help` for every subcommand.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _too_old() -> None:
    """Python < 3.12 is below loom's floor. Say so loudly; never let the guard fail open in silence.

    This function must stay parseable by old Pythons: no match, no `X | Y` at runtime.
    """
    msg = (
        f"loom needs Python 3.12+; `python3` here is {sys.version.split()[0]} "
        f"({sys.executable}). The loom guard is NOT enforcing until python3 is 3.12+."
    )
    event = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "guard" else None
    if event is None:
        print(f"loom: {msg}", file=sys.stderr)
        sys.exit(1)
    if event in ("session-start", "user-prompt-submit"):
        print(msg)  # plain stdout becomes context for both events
        sys.exit(0)
    enforce = os.environ.get("LOOM_OPTION_ENFORCE") or os.environ.get("CLAUDE_PLUGIN_OPTION_ENFORCE", "")
    if enforce.strip().lower() == "block":
        print(msg, file=sys.stderr)  # block mode fails closed
        sys.exit(2)
    print(json.dumps({"systemMessage": f"[warn] {msg}"}))
    sys.exit(0)


if sys.version_info < (3, 12):  # noqa: UP036 - the floor check must run on old Pythons
    _too_old()

sys.path.insert(0, str(Path(__file__).resolve().parent))

from loomlib.beads import bead_from_branch, read_bead  # noqa: E402
from loomlib.cli import build_parser, main  # noqa: E402
from loomlib.common import LoomError, dump_toml  # noqa: E402
from loomlib.config import loom_root  # noqa: E402
from loomlib.evidence import SCHEMA, VERDICTS, problems_of  # noqa: E402
from loomlib.pm import PM_FIELDS  # noqa: E402

__all__ = [
    "LoomError",
    "PM_FIELDS",
    "SCHEMA",
    "VERDICTS",
    "bead_from_branch",
    "build_parser",
    "dump_toml",
    "loom_root",
    "main",
    "problems_of",
    "read_bead",
]

if __name__ == "__main__":
    sys.exit(main())
