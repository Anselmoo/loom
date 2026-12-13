"""loom-28, REQ-RUN-04: the parallel workflow is written down.

references/manual.md has a "Parallel beads" section (worktree, `bead/<id>`, one test file per bead, merges one at
a time, `L status` streams). work-on-bead names the rebase onto main before close and the records
commit from the main checkout; loom-close names the one-branch-at-a-time merge with the acceptance
rerun and one line per bead id; references/close.md names both guard limits and the test-file role
rule. The two stations still pass `style_check.py --stations`.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import SCRIPT

ROOT = SCRIPT.parent.parent
README = ROOT / "references" / "manual.md"
WORK_ON_BEAD = ROOT / "skills" / "work-on-bead" / "SKILL.md"
LOOM_CLOSE = ROOT / "commands" / "loom-close.md"
CLOSE_REF = ROOT / "references" / "close.md"


def flat(path: Path) -> str:
    """The file's text in lower case with every run of white space as one space."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8")).lower()


def readme_section() -> str:
    """The text under the `## Parallel beads` heading, up to the next `## ` heading."""
    text = README.read_text(encoding="utf-8")
    match = re.search(r"^## Parallel beads\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert match, "manual.md has no '## Parallel beads' heading"
    return re.sub(r"\s+", " ", match.group(1)).lower()


@pytest.mark.parametrize(
    "phrase",
    [
        "worktree",
        "bead/<id>",
        "one test file per bead",
        "one at a time",
        "l bead dep",
        "--order dgraph",
        "l status",
        "drift",
        "idle",
    ],
)
def test_readme_section_names(phrase: str) -> None:
    assert phrase in readme_section()


@pytest.mark.parametrize("phrase", ["rebase onto main", "main checkout", "git -c <main>", "main moved since the claim"])
def test_work_on_bead_names(phrase: str) -> None:
    assert phrase in flat(WORK_ON_BEAD)


def test_work_on_bead_table_row_for_main_moved() -> None:
    rows = [r for r in WORK_ON_BEAD.read_text(encoding="utf-8").splitlines() if "main moved since the claim" in r]
    assert len(rows) == 1
    assert rows[0].startswith("|") and "rerun the acceptance" in rows[0].lower()


@pytest.mark.parametrize(
    "phrase",
    [
        "one branch at a time",
        "rebase onto main",
        "rerun the bead's acceptance",
        "--no-ff",
        "one line per bead id",
        "newer status wins",
    ],
)
def test_loom_close_names(phrase: str) -> None:
    assert phrase in flat(LOOM_CLOSE)


@pytest.mark.parametrize(
    "phrase",
    [
        "commit made inside a script",
        "file written by a shell command",
        "not checked by the edit guard",
        "role that may write code",
        "test file",
    ],
)
def test_close_reference_names(phrase: str) -> None:
    assert phrase in flat(CLOSE_REF)


@pytest.mark.parametrize("station", [WORK_ON_BEAD, LOOM_CLOSE], ids=lambda p: p.name)
def test_station_style_check_passes(station: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/style_check.py", "--stations", str(station.relative_to(ROOT))],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
