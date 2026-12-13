"""Every hook is one plain command from the plugin folder, so the directory's checks can follow it."""

from __future__ import annotations

import json
import re

from conftest import SCRIPT

HOOKS = json.loads((SCRIPT.parent.parent / "hooks" / "hooks.json").read_text())["hooks"]
PLAIN = re.compile(r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/scripts/loom\.py" guard [a-z-]+')


def test_every_hook_is_a_plain_command_from_the_plugin_root() -> None:
    commands = [hook["command"] for groups in HOOKS.values() for group in groups for hook in group["hooks"]]
    assert len(commands) == 5
    for command in commands:
        assert PLAIN.fullmatch(command), command
