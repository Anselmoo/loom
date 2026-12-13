"""Response templates: every command and agent names its template or is exempt."""

from __future__ import annotations

import re

from conftest import SCRIPT

PLUGIN = SCRIPT.parent.parent
MAPPING = {
    "commands/loom.md": "status-report",
    "commands/loom-status.md": "status-report",
    "commands/loom-close.md": "close-report",
    "agents/verifier.md": "close-report",
    "agents/decision-critic.md": "review-finding",
    "commands/loom-decide.md": "question-round",
    "commands/loom-claim.md": None,
    "commands/loom-override.md": None,
    "commands/loom-trace.md": None,
}
LINE = re.compile(r"^Response template: (?:`\$\{CLAUDE_PLUGIN_ROOT\}/(\S+)`|none, exempt)", re.MULTILINE)


def test_response_templates_exist_and_every_command_and_agent_names_one() -> None:
    """the harvester agent stays removed, so MAPPING no longer names it."""
    files = sorted(
        p.relative_to(PLUGIN).as_posix() for p in [*PLUGIN.glob("commands/*.md"), *PLUGIN.glob("agents/*.md")]
    )
    assert files == sorted(MAPPING)  # a new command or agent must be mapped (or exempted) here
    for rel, name in MAPPING.items():
        match = LINE.search((PLUGIN / rel).read_text(encoding="utf-8"))
        assert match, f"{rel} names no response template"
        if name is None:
            assert match.group(1) is None, f"{rel} should be exempt"
            continue
        assert match.group(1) == f"assets/templates/responses/{name}.md", rel
        template = PLUGIN / match.group(1)
        assert template.is_file(), template
        text = template.read_text(encoding="utf-8")
        assert "## Shape" in text and "## Filled example" in text, template
