"""Which changed files belong to a bead, shared by `close` and the metrics.

A record's changed files are everything from its claim commit to the working tree, untracked
files included. Only some of them are the bead's work: a locally modified settings file or an
untracked export from another tool must not be fingerprinted as the bead's, counted in its
`[lines]` or refused as off-scope. `classify` splits them into three lists:

- attributed: every file changed in the commits since the claim, plus every uncommitted file
  that is watched, under the bead's `paths`, predicted by the record, named by its acceptance
  or criterion commands, or under the loom root;
- own: the files `close` itself writes (the bead's evidence folder, the tracker export), which
  are proof about the work, not the work;
- outside: every other changed file.

Invariant the commit guard depends on: every watched changed file outside the loom root is
attributed, because a commit of a watched file missing from the fingerprint is blocked.

Imports only common, config and locks, so metrics and evidence can both import it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .common import changed_files, read_jsonl, sh
from .config import settings
from .locks import named_files, record_commands

EXPORT = ("work", "beads.jsonl")  # mirrors evidence.refresh_bead_export; scope cannot import evidence


@dataclass(frozen=True)
class Scope:
    """A record's changed files, split by who changed them.

    Attributes:
        attributed (list[str]): the bead's files, sorted.
        own (list[str]): files close itself writes, sorted.
        outside (list[str]): every other changed file, sorted.
    """

    attributed: list[str]
    own: list[str]
    outside: list[str]


def root_prefix(repo: Path, root: Path) -> str:
    """The loom root as a repo-relative prefix ending in "/"; "\\0" when the root is outside the repo."""
    try:
        return root.resolve().relative_to(repo.resolve()).as_posix().rstrip("/") + "/"
    except ValueError:
        return "\0"  # a loom root outside the repo matches no changed path


def store_item(root: Path, bead: str) -> dict:
    """The bead's line in `<root>/work/store.jsonl`, or {} when the store or the bead is missing."""
    path = root / "work" / "store.jsonl"
    for item in read_jsonl(path):
        if item.get("id") == bead:
            return item
    return {}


def under(path: str, prefix: str) -> bool:
    """True when `path` is `prefix` itself or lies below it as a folder; `src` never matches `srcx/a`."""
    bare = prefix.rstrip("/")
    return bool(bare) and (path == bare or path.startswith(bare + "/"))


def own_writes(repo: Path, root: Path, bead: str) -> tuple[str, str]:
    """(evidence folder prefix, export path) that close writes, repo-relative.

    Args:
        repo: the repository root.
        root: the loom root.
        bead: the bead id whose evidence folder close writes.

    Returns:
        tuple[str, str]: `<root>/evidence/<bead>/` and `<root>/work/beads.jsonl`.
    """
    prefix = root_prefix(repo, root)
    return f"{prefix}evidence/{bead}/", prefix + "/".join(EXPORT)


def _committed(repo: Path, base: str) -> set[str]:
    """Files changed in the commits base..HEAD."""
    return set(sh(["git", "diff", "--name-only", f"{base}..HEAD"], repo, check=False).splitlines())


def _named(repo: Path, record: dict) -> set[str]:
    """Files the record's acceptance and criterion commands name."""
    return {path for command in record_commands(record) for path in named_files(repo, command)}


def generated_outside(repo: Path, root: Path, record: dict) -> Callable[[str], bool]:
    """The test close and `check` share: a configured generated output outside the bead's scope.

    A path the acceptance or a criterion names, a predicted file and anything under the loom
    root stay in scope even when a `generated` glob matches them.

    Args:
        repo: the repository root.
        root: the loom root.
        record: the loaded record.toml.

    Returns:
        Callable[[str], bool]: True for a repo-relative path close leaves out of the fingerprint.
    """
    cfg = settings(repo)
    loom_prefix = root_prefix(repo, root)
    named = _named(repo, record) | set(record.get("predicted_files", []))
    return lambda path: cfg.is_generated(path) and path not in named and not under(path, loom_prefix)


def classify(repo: Path, root: Path, record: dict, paths: list[str] | None) -> Scope:
    """Split the record's changed files into attributed, own and outside.

    Args:
        repo: the repository root.
        root: the loom root.
        record: the loaded record.toml; needs `bead` and `[before] sha`.
        paths: the bead's `paths` from the store, None or [] when it has none.

    Returns:
        Scope: the three sorted, disjoint lists; together they are every changed file.
    """
    base = record["before"]["sha"]
    evidence_prefix, export = own_writes(repo, root, record["bead"])
    loom_prefix = root_prefix(repo, root)
    committed = _committed(repo, base)
    cfg = settings(repo)
    watched = cfg.watched
    claimed = [*(paths or []), loom_prefix]
    named = _named(repo, record) | set(record.get("predicted_files", []))
    generated = generated_outside(repo, root, record)
    found: dict[str, list[str]] = {"attributed": [], "own": [], "outside": []}
    for path in changed_files(repo, base):
        if path == export or path.startswith(evidence_prefix):
            found["own"].append(path)
        elif generated(path):
            found["outside"].append(path)
        elif path in committed or path in named or watched(path) or any(under(path, p) for p in claimed):
            found["attributed"].append(path)
        else:
            found["outside"].append(path)
    return Scope(**found)
