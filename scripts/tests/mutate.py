#!/usr/bin/env python3
"""POC — not production code, may be deleted.

Mutation check for the four rules this release depends on. Copies the plugin to a temporary
folder, plants one defect at a time, runs the test suite there and reports whether at least
one test fails. The working tree is never modified.

    uv run --no-project --with pytest python3 scripts/tests/mutate.py

Exit 0 when every mutant is killed (at least one test fails for each), else 1.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]

MUTANTS = [
    (
        "guard path filter",
        "scripts/loomlib/guard.py",
        "return rel is not None and not in_loom_root(ctx, rel) and ctx.cfg.watched(rel)",
        "return rel is not None and not in_loom_root(ctx, rel)",
    ),
    ("stop loop guard", "scripts/loomlib/guard.py", 'if payload.get("stop_hook_active"):', "if False:"),
    (
        "trace loose-end rule (REQ without bead)",
        "scripts/loomlib/trace.py",
        "if not beads_for(g, req_id) and not _deferred(req):",
        "if False:",
    ),
    (
        "override expiry",
        "scripts/loomlib/overrides.py",
        "return end is not None and at < end",
        "return end is not None",
    ),
]


def run_tests(root: Path, fail_fast: bool) -> tuple[int, str]:
    cmd = [sys.executable, "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider", str(root / "scripts" / "tests")]
    cmd += [f"--ignore={root / 'scripts' / 'tests' / name}" for name in ("test_ratchet.py", "test_mutation_score.py")]
    if fail_fast:
        cmd.insert(4, "-x")
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
    failed = [line for line in out.stdout.splitlines() if line.startswith("FAILED")]
    totals = [line for line in out.stdout.splitlines() if " passed" in line or " failed" in line]
    return out.returncode, "\n".join(failed[:1] + totals[-1:])


def main() -> int:
    survivors = 0
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "loom"
        shutil.copytree(
            PLUGIN,
            copy,
            ignore=shutil.ignore_patterns(
                "__pycache__", ".pytest_cache", ".git", ".tox", ".beads", ".ruff_cache", ".venv", "evals"
            ),
        )
        code, summary = run_tests(copy, fail_fast=False)
        print(f"baseline: {'PASS' if code == 0 else 'FAIL'}  {summary.splitlines()[-1] if summary else ''}")
        if code != 0:
            print("baseline fails; fix the suite before judging mutants")
            return 1
        print("| mutant | file | result | first failing test |")
        print("|---|---|---|---|")
        for name, rel, old, new in MUTANTS:
            target = copy / rel
            original = target.read_text(encoding="utf-8")
            if original.count(old) != 1:
                print(f"| {name} | {rel} | NOT APPLIED (pattern found {original.count(old)}x) | - |")
                survivors += 1
                continue
            target.write_text(original.replace(old, new), encoding="utf-8")
            code, summary = run_tests(copy, fail_fast=True)
            target.write_text(original, encoding="utf-8")
            failed = [line.split(" ")[1] for line in summary.splitlines() if line.startswith("FAILED")]
            killed = code != 0
            survivors += 0 if killed else 1
            print(
                f"| {name} | {rel} | {'killed' if killed else 'SURVIVED'} | "
                f"{failed[0].split('/')[-1].split(' - ')[0] if failed else '-'} |"
            )
    return 0 if survivors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
