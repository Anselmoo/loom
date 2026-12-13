"""A process standard with its gates."""

from __future__ import annotations

import re

from conftest import SCRIPT

PLUGIN = SCRIPT.parent.parent
REPO = PLUGIN  # the repo root is the plugin


def test_standard_template_exists_and_front_door_creates_it() -> None:
    template = (PLUGIN / "assets" / "templates" / "STANDARD.md").read_text()
    assert "## Gates" in template and "gate:" in template
    front_door = (PLUGIN / "commands" / "loom.md").read_text()
    assert "assets/templates/STANDARD.md" in front_door and "<root>/STANDARD.md" in front_door


def test_standard_template_filled_for_loom_with_floor_and_envs() -> None:
    """the 0.5.0 rule replaces the filled loom/STANDARD.md of the wiped 0.4.0 run.

    The template keeps a runtime floor and its gates, and the front door names
    `<root>/STANDARD.md` as the one place for process rules.
    """
    template = (PLUGIN / "assets" / "templates" / "STANDARD.md").read_text()
    for section in ("## Runtime", "## Gates", "## Branches and commits"):
        assert section in template, section
    assert re.search(r"^  - gate: ", template, re.M)
    front_door = (PLUGIN / "commands" / "loom.md").read_text()
    line = next(x for x in front_door.splitlines() if "<root>/STANDARD.md" in x)
    assert "process rules" in line.lower()
