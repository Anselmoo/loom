"""POC — not production code, may be deleted.

Per-function locks on the acceptance test.

Claim hashes every `def test_<name>` in the .py files the acceptance command names;
`amend --why test-first` adds the bead's new failing test functions. A lock is
"file::function" -> sha256 of the function's source, from its first decorator line to its
last line, so an added skip marker counts as a change. Close refuses when a locked function
changed or vanished, when the acceptance or a criterion names a `::test_` id that no lock
covers, and when a named test file holds a `test_` function without a lock: a
new test in a shared file must be locked with `amend --why test-first` before close.
"""

from __future__ import annotations

import ast
import hashlib
import os
import shlex
from pathlib import Path


def _words(command: str) -> list[str]:
    """Shell words of a command; a command shlex cannot split falls back to whitespace."""
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def _relative(repo: Path, path: str) -> str:
    """A repo-relative posix path; an absolute path outside the repo is kept as given."""
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(repo.resolve())
        except ValueError:
            return candidate.as_posix()
    return Path(os.path.normpath(candidate)).as_posix()


def named_files(repo: Path, command: str) -> list[str]:
    """The .py files a command names, as plain paths or as the file part of `file.py::name` ids.

    Args:
        repo: the repository the command runs in.
        command: the shell command.

    Returns:
        list[str]: sorted, unique repo-relative paths; the files need not exist.
    """
    files = {_relative(repo, word.split("::", 1)[0]) for word in _words(command)}
    return sorted(f for f in files if f.endswith(".py"))


def named_test_ids(repo: Path, command: str) -> list[str]:
    """The `file.py::...::test_x` ids a command names, as lock keys `file.py::test_x`.

    A class segment is dropped and a parametrisation suffix `[...]` is cut, so
    `f.py::TestA::test_x[1]` is covered by the lock `f.py::test_x`.
    """
    keys = set()
    for word in _words(command):
        parts = word.split("::")
        name = parts[-1].split("[", 1)[0]
        if len(parts) > 1 and parts[0].endswith(".py") and name.startswith("test_"):
            keys.add(f"{_relative(repo, parts[0])}::{name}")
    return sorted(keys)


def function_hashes(repo: Path, path: str) -> dict[str, str]:
    """sha256 of every `test_` function's source in one file, keyed by function name.

    The source runs from the first decorator line to the function's last line. Test methods
    of a class count too; two functions with one name hash as their concatenated sources.

    Args:
        repo: the repository root.
        path: the repo-relative file.

    Returns:
        dict[str, str]: name -> hex digest; empty when the file is missing or does not parse.
    """
    try:
        text = (repo / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    return source_hashes(text)


def source_hashes(text: str) -> dict[str, str]:
    """`function_hashes` for source text: what a file held at some commit hashes the same way.

    Args:
        text: the file's source.

    Returns:
        dict[str, str]: name -> hex digest; empty when the text does not parse.
    """
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return {}
    lines = text.splitlines()
    sources: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_"):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            end = node.end_lineno or node.lineno
            sources.setdefault(node.name, []).append("\n".join(lines[start - 1 : end]))
    return {name: hashlib.sha256("\n".join(parts).encode()).hexdigest() for name, parts in sources.items()}


def lock_tests(repo: Path, command: str, locks: dict[str, str]) -> int:
    """Add a lock for every test function in the command's files that has none yet.

    An existing lock is never re-hashed, so a later lock call cannot launder an edit.

    Args:
        repo: the repository root.
        command: the acceptance or criterion command.
        locks: the record's `[locks]` table, changed in place.

    Returns:
        int: how many locks were added.
    """
    added = 0
    for path in named_files(repo, command):
        for name, digest in function_hashes(repo, path).items():
            key = f"{path}::{name}"
            if key not in locks:
                locks[key] = digest
                added += 1
    return added


def record_commands(record: dict) -> list[str]:
    """The commands close reruns that may name tests: the acceptance, then every criterion.

    The neighbour command is left out: it guards other beads' tests, not this bead's.

    Args:
        record: the loaded record.toml.

    Returns:
        list[str]: the non-empty commands in record order.
    """
    commands = [record.get("run", ""), *(c.get("run", "") for c in record.get("criteria", []))]
    return [command for command in commands if command]


def unlocked_functions(repo: Path, record: dict) -> list[tuple[str, str]]:
    """Every `test_` function in a file a record command names that has no lock.

    Files that do not exist or do not parse hold no functions and are ignored. A function
    named by two commands is reported once, with the first command naming its file.

    Args:
        repo: the repository root.
        record: the loaded record.toml.

    Returns:
        list[tuple[str, str]]: (lock key `file.py::test_x`, command naming the file), in
        command order, then file order, then function name order.
    """
    locks = record.get("locks", {})
    found: dict[str, str] = {}
    for command in record_commands(record):
        for path in named_files(repo, command):
            for name in sorted(function_hashes(repo, path)):
                key = f"{path}::{name}"
                if key not in locks:
                    found.setdefault(key, command)
    return list(found.items())


def broken_locks(repo: Path, record: dict) -> list[tuple[str, str]]:
    """Every locked function that vanished or whose source changed since it was locked.

    Args:
        repo: the repository root.
        record: the loaded record.toml.

    Returns:
        list[tuple[str, str]]: (lock key, "vanished" | "changed since it was locked"), in key order.
    """
    found: list[tuple[str, str]] = []
    current: dict[str, dict[str, str]] = {}
    for key, digest in sorted(record.get("locks", {}).items()):
        path, name = key.rsplit("::", 1)
        now_digest = current.setdefault(path, function_hashes(repo, path)).get(name)
        if now_digest is None:
            found.append((key, "vanished"))
        elif now_digest != digest:
            found.append((key, "changed since it was locked"))
    return found


def lock_problems(repo: Path, record: dict) -> list[str]:
    """Why close must refuse: changed or vanished locked functions, unlocked named ids.

    A record without `[locks]` has nothing locked; its acceptance or a criterion may still
    name an id no lock covers. Unlocked functions in named files are reported apart, by
    `unlocked_functions`, because their fix is an amend, not a restore.

    Args:
        repo: the repository root.
        record: the loaded record.toml.

    Returns:
        list[str]: one line per problem, empty when close may run.
    """
    locks = record.get("locks", {})
    found = [f"locked test {key} {how}" for key, how in broken_locks(repo, record)]
    named: dict[str, None] = {}
    for command in record_commands(record):
        named.update(dict.fromkeys(named_test_ids(repo, command)))
    for key in named:
        if key not in locks:
            found.append(f"the acceptance names {key}, which no lock covers")
    return found
