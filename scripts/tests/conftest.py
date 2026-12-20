"""POC — not production code, may be deleted.

Shared fixtures: a throwaway git repo with a committed bd export, and a runner that feeds
hook JSON to `loom.py guard <event>` in a real subprocess, as Claude Code does.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "loom.py"
_spec = importlib.util.spec_from_file_location("loom_entry", SCRIPT)
assert _spec is not None and _spec.loader is not None
loom = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(loom)

BEADS = [
    {
        "id": "tl-b1n.1",
        "title": "Read a CSV with a header",
        "issue_type": "feature",
        "acceptance_criteria": "header row is read (`test -f src/feature.txt`)",
        "spec_id": "REQ-IO-01",
    },
    {"id": "tl-doc", "title": "Fix a typo", "issue_type": "chore"},
    {
        "id": "tl-two",
        "title": "Second feature",
        "issue_type": "feature",
        "acceptance_criteria": "`test -f src/two.txt`",
        "spec_id": "REQ-IO-02",
    },
]
FAILING_TEST = "test -f src/feature.txt"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def clear_options(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("CLAUDE_PLUGIN_OPTION_"):
            monkeypatch.delenv(key)


BRIEF = "# BRIEF\n- SC-1: a CSV reads — tested by: `true`\n- Q-01: Is the first row a header? — default: yes\n"
REQS = (
    "### REQ-IO-01 — Read the header row\n- statement: the first row names the columns\n"
    "- source: SC-1, Q-01\n- acceptance: [1] (`test -f src/feature.txt`)\n- depends-on: —\n- release: 0.1\n\n"
    "### REQ-IO-02 — Second feature\n- statement: two\n- source: SC-1\n"
    "- acceptance: [1] (`test -f src/two.txt`)\n- depends-on: REQ-IO-01\n- release: 0.1\n"
)
DECISION = (
    "## D-001 — 2026-12-12\n- decision: the first row is a header\n- answers: Q-01\n"
    "- door: two-way\n- reversal condition: a file without a header\n- parents: —\n"
    "- research: research/Q-01.md\n- mode: confirmed (t)\n"
)
RESEARCH = (
    "# Q-01 research\n\n## Basis\n- derivation: a CSV header names the columns\n"
    "- measured: 40 of 40 sample files start with a header row (`python probe.py samples/`)\n\n"
    "## Notes\n- 2026-12-12: first pass\n"
)


def write_chain(root: Path) -> None:
    """A complete Brief -> REQ -> Q -> D chain for the beads above, so claims pass the gate."""
    (root / "requirements").mkdir(parents=True, exist_ok=True)
    (root / "decisions").mkdir(parents=True, exist_ok=True)
    (root / "BRIEF.md").write_text(BRIEF)
    (root / "requirements" / "io.md").write_text(REQS)
    (root / "decisions" / "D-001.md").write_text(DECISION)
    (root / "research").mkdir(parents=True, exist_ok=True)
    (root / "research" / "Q-01.md").write_text(RESEARCH)  # measured, so a one-way D-001 passes the research gate


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LOOM_ROOT", raising=False)
    clear_options(monkeypatch)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # no bd: read the committed export
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.org")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "config", "commit.gpgsign", "false")  # a person's signing agent must not decide a test
    (tmp_path / "loom" / "work").mkdir(parents=True)
    (tmp_path / "loom" / "work" / "beads.jsonl").write_text("\n".join(json.dumps(b) for b in BEADS) + "\n")
    write_chain(tmp_path / "loom")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "base.txt").write_text("x\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "x.md").write_text("doc\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "chore: init")
    git(tmp_path, "checkout", "-qb", "slice/tl-b1n.1")
    return tmp_path


@dataclass
class HookResult:
    code: int
    stdout: str
    stderr: str


def hook(repo: Path, event: str, payload: dict, enforce: str | None = "block", **options: str | None) -> HookResult:
    """Run `loom.py guard <event>` with the payload on stdin, as a Claude Code hook would."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_PLUGIN_OPTION_")}
    env["PATH"] = "/usr/bin:/bin"
    if enforce:
        env["CLAUDE_PLUGIN_OPTION_ENFORCE"] = enforce
    for key, value in options.items():
        if value is not None:
            env[f"CLAUDE_PLUGIN_OPTION_{key.upper()}"] = value
    body = {"session_id": "t", "cwd": str(repo), "hook_event_name": event, **payload}
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "guard", event],
        input=json.dumps(body),
        capture_output=True,
        text=True,
        cwd=repo,
        env=env,
    )
    return HookResult(out.returncode, out.stdout, out.stderr)


def edit(repo: Path, rel: str, tool: str = "Edit", **kw: str | None) -> HookResult:
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return hook(repo, "pre-tool-use", {"tool_name": tool, "tool_input": {key: str(repo / rel)}}, **kw)


def bash(repo: Path, command: str, **kw: str | None) -> HookResult:
    return hook(repo, "pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": command}}, **kw)


def stop(repo: Path, active: bool, **kw: str) -> HookResult:
    return hook(repo, "stop", {"stop_hook_active": active}, **kw)
