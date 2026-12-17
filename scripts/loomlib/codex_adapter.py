"""Translate Codex hook payloads into the shared guard's decisions."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

from . import guard
from .resume import inspect_resume, write_checkpoint

PATCH_FILE = re.compile(r"^\*\*\* (?:Add File:|Update File:|Delete File:|Move to:)\s*(.+)$")


def patch_paths(patch: str, cwd: Path) -> list[Path]:
    paths = []
    for line in patch.splitlines():
        match = PATCH_FILE.fullmatch(line)
        if match:
            paths.append((cwd / match[1]).resolve())
    return paths


def run(event: str, payload: dict) -> int:
    """The guard remains the policy engine; only transport differs."""
    os.environ["LOOM_RUNTIME"] = "codex"
    ctx = guard.context(payload)
    if ctx is None or ctx.cfg.enforce == "off":
        return 0
    if event in ("interrupt", "session-end"):
        write_checkpoint(ctx.repo, ctx.root, event)
        return 0
    if event == "session-start":
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = guard.session_start(ctx)
        status = inspect_resume(ctx.repo, ctx.root)
        message = buffer.getvalue().strip() + "\nLoom recovery: " + status["next"]
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message}}))
        return code
    if event == "pre-tool-use" and payload.get("tool_name") == "apply_patch":
        tool_input = payload.get("tool_input") or {}
        cwd = Path(tool_input.get("workdir") or payload.get("cwd") or ctx.repo)
        if not cwd.is_absolute():
            cwd = ctx.repo / cwd
        paths = patch_paths(str(tool_input.get("command") or tool_input.get("patch") or ""), cwd)
        if not paths:
            return guard.emit(
                ctx, event, guard.Verdict("loom: could not identify apply_patch paths; inspect the patch")
            )
        notice = None
        for path in paths:
            verdict = guard.decide_edit(ctx, guard.relative(ctx, str(path)), str(path))
            if verdict.reason:
                return guard.emit(ctx, event, verdict)
            if verdict.notice:
                notice = verdict
        return guard.emit(ctx, event, notice or guard.Verdict())
    if event == "pre-tool-use" and payload.get("tool_name") in ("shell_command", "exec_command"):
        payload = {**payload, "tool_name": "Bash"}
    return guard.run(event, json.dumps(payload))


def main() -> int:
    event = sys.argv[1]
    try:
        payload = json.load(sys.stdin)
        return run(event, payload)
    except Exception as error:
        print(f"loom Codex adapter: {type(error).__name__}: {error}", file=sys.stderr)
        return 2 if event == "pre-tool-use" else 0
