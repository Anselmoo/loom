"""loom-16, REQ-STAT-02, D-003, D-007: work-packages branches by tables and calls no `bd`.

SKILL.md orders beads with `L bead dep` and lists them with `--order dgraph`, names the
parallel-group rule (one test file per bead) and the one-span acceptance rule. Neither SKILL.md
nor formats.md calls `bd dep`, `bd create` or `bd update`; the formats.md Bead row points to
`L bead new`. The station passes `style_check.py --stations`.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from conftest import SCRIPT

ROOT = SCRIPT.parent.parent
SKILL = ROOT / "skills" / "work-packages" / "SKILL.md"
FORMATS = ROOT / "references" / "formats.md"
BD_CALL = re.compile(r"\bbd (dep|create|update)\b")


def test_skill_orders_with_bead_dep_and_dgraph() -> None:
    text = SKILL.read_text()
    assert "L bead dep" in text
    assert "--order dgraph" in text


def test_skill_acceptance_has_exactly_one_backticked_span() -> None:
    assert "exactly one backticked span" in SKILL.read_text()


def test_skill_names_one_test_file_per_bead() -> None:
    assert "one test file per bead" in SKILL.read_text()


def test_no_bd_dep_create_update_calls() -> None:
    for path in (SKILL, FORMATS):
        assert not BD_CALL.search(path.read_text()), path.name


def test_formats_bead_row_points_to_bead_new() -> None:
    rows = [line for line in FORMATS.read_text().splitlines() if line.startswith("| Bead |")]
    assert len(rows) == 1
    assert "L bead new" in rows[0]


def test_station_style_check_passes() -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/style_check.py", "--stations", "skills/work-packages/SKILL.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
