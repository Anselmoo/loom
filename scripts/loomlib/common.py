"""POC — not production code, may be deleted.

Git and shell helpers shared by every loomlib module. Standard library only.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path


class LoomError(Exception):
    """A refusal with a message for the user; exit code 1."""


def sh(cmd: list[str], cwd: Path, check: bool = True) -> str:
    out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and out.returncode != 0:
        raise LoomError(f"{' '.join(cmd)} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def conflict_marker_lines(text: str) -> list[int]:
    """Git's standard and diff3 conflict markers, including a non-default marker width."""
    marker = re.compile(r"^(?:<{7,}|\|{7,}|={7,}|>{7,})(?:\s.*)?$")
    return [number for number, line in enumerate(text.splitlines(), 1) if marker.fullmatch(line.lstrip())]


def read_jsonl(path: Path) -> list[dict]:
    """Read a complete JSONL store, rejecting a broken merge with file and line numbers."""
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    conflicts = conflict_marker_lines(text)
    if conflicts:
        lines = ", ".join(map(str, conflicts))
        raise LoomError(f"{path}: unresolved Git conflict markers at lines {lines}; resolve the merge first")
    items = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as error:
            raise LoomError(f"{path}:{number}: invalid JSONL: {error.msg}") from error
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            raise LoomError(f"{path}:{number}: store entry needs a non-empty string id")
        items.append(item)
    return items


def repo_root(start: Path) -> Path:
    return Path(sh(["git", "rev-parse", "--show-toplevel"], start))


def head(repo: Path) -> str:
    return sh(["git", "rev-parse", "HEAD"], repo)


def current_branch(repo: Path) -> str:
    return sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo, check=False) or "HEAD"


def changed_files(repo: Path, base: str) -> list[str]:
    """Files changed from base to the working tree, committed or not."""
    tracked = sh(["git", "diff", "--name-only", base], repo).splitlines()
    untracked = sh(["git", "ls-files", "--others", "--exclude-standard"], repo).splitlines()
    return sorted({p for p in tracked + untracked if p})


def blob_of(repo: Path, path: str) -> str:
    """The git blob id of a working-tree file, or "deleted"."""
    if not (repo / path).is_file():
        return "deleted"
    return sh(["git", "hash-object", "--", path], repo)


def run_shell(cmd: str, repo: Path) -> tuple[int, str]:
    """Run the developer's own acceptance command. Only open/close/amend call this."""
    out = subprocess.run(cmd, cwd=repo, shell=True, capture_output=True, text=True)
    return out.returncode, f"$ {cmd}\n{out.stdout}{out.stderr}\n[exit {out.returncode}]\n"


def now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    # JSON escapes are valid TOML and cover every control character TOML forbids except DEL.
    return json.dumps(str(value), ensure_ascii=False).replace("\x7f", "\\u007F")


BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def toml_key(key: str) -> str:
    """A bare TOML key when it may be one, else a quoted key (e.g. "file.py::test_a")."""
    return key if BARE_KEY.fullmatch(key) else json.dumps(key, ensure_ascii=False)


def dump_toml(data: dict) -> str:
    """Top-level keys, one level of [tables] and [[arrays of tables]]."""
    lines: list[str] = []
    for key, value in data.items():
        if not isinstance(value, dict) and not _is_table_array(value):
            lines.append(f"{toml_key(key)} = {toml_value(value)}")
    for name, value in data.items():
        if isinstance(value, dict):
            lines.append("")
            lines.append(f"[{toml_key(name)}]")
            lines.extend(f"{toml_key(k)} = {toml_value(v)}" for k, v in value.items())
        elif _is_table_array(value):
            for item in value:
                lines.append("")
                lines.append(f"[[{toml_key(name)}]]")
                lines.extend(f"{toml_key(k)} = {toml_value(v)}" for k, v in item.items())
    return "\n".join(lines) + "\n"


def _is_table_array(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)
