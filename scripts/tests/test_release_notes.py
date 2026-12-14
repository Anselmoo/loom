"""Which lines of a pull request body `.github/scripts/release.py` writes into CHANGELOG.md.

Only the bullet items under `## Changelog` count, with their indented continuation lines.
Anything else in that section (a footer, a loose paragraph) stays out; no bullets at all
falls back to the pull request title as one bullet.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "release.py"
_spec = importlib.util.spec_from_file_location("release_script", SCRIPT)
assert _spec is not None and _spec.loader is not None
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

FOOTER = "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"


def test_footer_after_the_bullets_is_dropped() -> None:
    body = (
        "Adds JSON output to tally.\n\n"
        "## Changelog\n\n"
        "- `tally --json` prints lines, words and bytes as JSON\n"
        "- `tally` counts a last line without a newline\n\n"
        f"{FOOTER}\n"
    )
    assert release.notes_from("7", "Add JSON", body) == (
        "- `tally --json` prints lines, words and bytes as JSON\n- `tally` counts a last line without a newline"
    )


def test_no_changelog_section_gives_the_title_bullet() -> None:
    assert release.notes_from("7", "Add JSON", f"Adds JSON output.\n\n{FOOTER}\n") == "- Add JSON (#7)"


def test_section_without_bullets_gives_the_title_bullet() -> None:
    body = f"## Changelog\n\nSee the commits.\n\n{FOOTER}\n"
    assert release.notes_from("7", "Add JSON", body) == "- Add JSON (#7)"


def test_continuation_lines_and_sub_bullets_are_kept() -> None:
    body = (
        "## Changelog\n"
        "- `tally --json` prints one object\n"
        "  with the keys lines, words and bytes\n"
        "  - `--pretty` indents it\n"
        "\n"
        "- `tally` reads `\\r\\n` endings\n"
        "A loose paragraph after the list.\n"
        "  indented, but after the paragraph\n"
        "## Notes\n"
        "- not in the changelog\n"
    )
    assert release.notes_from("7", "Add JSON", body) == (
        "- `tally --json` prints one object\n"
        "  with the keys lines, words and bytes\n"
        "  - `--pretty` indents it\n"
        "- `tally` reads `\\r\\n` endings"
    )
