"""POC — not production code, may be deleted.

Where the loom folder is and what the hooks enforce.

Order for every value, first hit wins:
  1. --root or $LOOM_ROOT (root only)
  2. the plugin option the person set in /config ($CLAUDE_PLUGIN_OPTION_<KEY>)
  3. the same options as last seen by a hook (<git-dir>/loom-options.toml)
  4. the repo: [tool.loom] in pyproject.toml, or .loom.toml
  5. the default

Why this order (verified on Claude Code 2.1.332 with a probe hook): Claude Code exports
CLAUDE_PLUGIN_OPTION_<KEY> only for options that hold a value; unset options are not
exported. The manifest leaves root, watch and bead_types empty by default, so a saved,
untouched dialog never hides a repo's [tool.loom] values; one repo watches src/, another
crates/ and python/. `enforce` is the exception: the stricter of /config and repo applies
(see strictest_enforce), so neither side can quietly loosen the other.

Hook processes receive the options; commands Claude runs through Bash do not. Every hook
writes the options it saw to <git-dir>/loom-options.toml (never committed, one per worktree),
and the CLI reads them as layer 3, so hooks and commands resolve the same values.
`owner` is the exception to the order: it comes from the repo's [tool.loom] only, never from
/config, the cached options or the environment. The claim gate counts a D-entry without a
`mode:` line as confirmed when the owner decided or confirmed it, so a process that could set
the owner could name itself and pass the gate.
`loom.py status` prints each value with its source.
"""

from __future__ import annotations

import os
import subprocess
import tomllib
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path

from .common import LoomError

ENFORCE_LEVELS = ("off", "warn", "block")
# who answers open questions; the stricter of /config and repo wins (ask > suggest > overnight)
ANSWERS_LEVELS = ("overnight", "suggest", "ask")
# `owner` is not a key here: it is read from the repo file only (see settings)
KEYS = ("root", "watch", "enforce", "bead_types", "tracker", "answers")
DEFAULTS = {"root": "loom", "watch": "src/", "enforce": "warn", "bead_types": "bug,feature", "tracker": "auto"}


def repo_config(repo: Path) -> dict:
    """[tool.loom] from pyproject.toml, or .loom.toml ([tool.loom] or top level)."""
    pyproject = repo / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        section = data.get("tool", {}).get("loom")
        if section:
            return section
    dotfile = repo / ".loom.toml"
    if dotfile.is_file():
        data = tomllib.loads(dotfile.read_text(encoding="utf-8"))
        return data.get("tool", {}).get("loom", data)
    return {}


def env_options() -> dict[str, str]:
    found = {}
    for key in KEYS:
        value = os.environ.get(f"LOOM_OPTION_{key.upper()}") or os.environ.get(f"CLAUDE_PLUGIN_OPTION_{key.upper()}")
        if value not in (None, ""):
            found[key] = value
    return found


def options_cache(repo: Path) -> Path | None:
    out = subprocess.run(
        ["git", "rev-parse", "--git-path", "loom-options.toml"], cwd=repo, capture_output=True, text=True
    )
    if out.returncode != 0 or not out.stdout.strip():
        return None
    path = Path(out.stdout.strip())
    path = path if path.is_absolute() else repo / path
    if os.environ.get("LOOM_RUNTIME") == "codex":
        return path.with_name("loom-options-codex.toml")
    return path


def cached_options(repo: Path) -> dict[str, str]:
    path = options_cache(repo)
    if not path or not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        return {}
    return {k: str(v) for k, v in data.items() if k in KEYS and v not in (None, "")}


def remember_options(repo: Path) -> None:
    """Called by every hook: store what /config set, or forget it when nothing is set."""
    path = options_cache(repo)
    if not path:
        return
    options = env_options()
    if not options:
        path.unlink(missing_ok=True)
        return
    lines = ["# written by the loom hooks: plugin options as set in /config"]
    lines += [f"{k} = {_quote(v)}" for k, v in sorted(options.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _split(value: object) -> list[str]:
    items = [str(v) for v in value] if isinstance(value, list) else str(value).split(",")
    return [i.strip() for i in items if i.strip()]


def resolve(repo: Path, key: str) -> tuple[object, str]:
    """(value, source) for one key, following the order in the module docstring."""
    for source, layer in (
        ("/config", env_options()),
        ("/config (cached by hook)", cached_options(repo)),
        ("repo [tool.loom]", repo_config(repo)),
    ):
        value = layer.get(key)
        if value not in (None, "", []):
            return value, source
    return DEFAULTS[key], "default"


def opted_in(repo: Path) -> bool:
    """True when this repo asked for loom: [tool.loom], .loom.toml, $LOOM_ROOT or an existing loom folder.

    The hooks run in every session, so a repo that never opted in must see nothing from them.
    """
    if os.environ.get("LOOM_ROOT") or (repo / ".loom.toml").is_file() or repo_config(repo):
        return True
    return loom_root(repo, None).is_dir()


def _git_out(repo: Path, *args: str) -> str:
    """stdout of a git command, stripped; "" when git fails."""
    out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return out.stdout.strip() if out.returncode == 0 else ""


def _remote_heads(repo: Path) -> dict[str, str]:
    """remote -> the branch its `refs/remotes/<remote>/HEAD` points at, e.g. `upstream/main`.

    Remotes without a remote HEAD (never cloned from, or `set-head --delete`) are left out.
    """
    heads: dict[str, str] = {}
    for remote in _git_out(repo, "remote").splitlines():
        target = _git_out(repo, "symbolic-ref", "--quiet", f"refs/remotes/{remote}/HEAD")
        if target:
            heads[remote] = target.removeprefix("refs/remotes/")
    return heads


def _remote_tracking_defaults(repo: Path) -> dict[str, str]:
    """remote -> `<remote>/main`, else `<remote>/master`, for remotes that have such a ref.

    A CI checkout often fetches `origin/main` without setting `origin/HEAD` or creating a
    local `main`; this finds that ref. Remotes with neither ref are left out.
    """
    found: dict[str, str] = {}
    for remote in _git_out(repo, "remote").splitlines():
        for branch in ("main", "master"):
            if _git_out(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{branch}"):
                found[remote] = f"{remote}/{branch}"
                break
    return found


def _pick_remote(found: dict[str, str], what: str) -> str | None:
    """The ref of `origin` when it is among `found`, else of the only remote, else None when empty.

    Raises:
        LoomError: several remotes, none of them `origin`; the message names `what`, the
            candidates, `[tool.loom] base` and `--base`.
    """
    if "origin" in found:
        return found["origin"]
    if len(found) == 1:
        return next(iter(found.values()))
    if found:
        raise LoomError(
            f"cannot choose a base: remotes {', '.join(sorted(found.values()))} each have {what}; "
            'set [tool.loom] base = "<ref>" or pass --base <ref>'
        )
    return None


def _local_default_branch(repo: Path) -> str | None:
    """`init.defaultBranch` when that branch exists locally, else `main`, else `master`, else None."""
    candidates = [_git_out(repo, "config", "init.defaultBranch"), "main", "master"]
    for branch in candidates:
        if branch and _git_out(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
            return branch
    return None


def default_base(repo: Path) -> str:
    """The ref `loom.py check` diffs against when `--base` is not given.

    First hit wins: a non-empty `$CI_MERGE_REQUEST_DIFF_BASE_SHA`; `base` in the repo's
    [tool.loom] (repo file only, like `owner`, not a plugin option); the remote HEAD of the
    only remote that has one, or of `origin` when several have one; a remote-tracking
    `<remote>/main` or `<remote>/master` (main first), again `origin` first, else the only
    remote with one; the local default branch (`init.defaultBranch` when it exists, else
    `main`, else `master`).

    Args:
        repo: the repository root.

    Returns:
        str: a ref or sha git can resolve, e.g. `upstream/main` or `main`.

    Raises:
        LoomError: several remotes have a HEAD, or (without remote HEADs) several have a
            tracking main or master, and none is `origin`; or nothing above exists. The
            message names `[tool.loom] base` and `--base`.
    """
    ci_base = os.environ.get("CI_MERGE_REQUEST_DIFF_BASE_SHA", "").strip()
    if ci_base:
        return ci_base
    configured = str(repo_config(repo).get("base", "")).strip()
    if configured:
        return configured
    remote = _pick_remote(_remote_heads(repo), "a HEAD") or _pick_remote(
        _remote_tracking_defaults(repo), "a main or master"
    )
    if remote:
        return remote
    local = _local_default_branch(repo)
    if local is None:
        raise LoomError(
            "cannot choose a base: no remote HEAD, no remote main or master and no local main or master branch; "
            'set [tool.loom] base = "<ref>" or pass --base <ref>'
        )
    return local


def loom_root(repo: Path, override: str | None) -> Path:
    name = override or os.environ.get("LOOM_ROOT")
    if not name:
        name, _ = resolve(repo, "root")
    return repo / str(name)


@dataclass(frozen=True)
class Settings:
    enforce: str
    watch: tuple[str, ...]
    bead_types: tuple[str, ...]
    sources: dict = field(default_factory=dict, compare=False)
    tracker: str = "auto"
    answers: str = "ask"
    owner: str = ""  # whose `decided by:` or `confirmed by` confirms a D-entry without `mode:`
    generated: tuple[str, ...] = ()

    def is_generated(self, rel_path: str) -> bool:
        """Only configured, unwatched outputs may be excluded from a bead's fingerprint."""
        return not self.watched(rel_path) and any(fnmatchcase(rel_path, pattern) for pattern in self.generated)

    def watched(self, rel_path: str) -> bool:
        return any(rel_path == w.rstrip("/") or rel_path.startswith(_dir(w)) for w in self.watch)

    def describe(self) -> list[str]:
        return [
            f"enforce = {self.enforce} ({self.sources.get('enforce')})",
            f"watch = {','.join(self.watch)} ({self.sources.get('watch')})",
            f"bead_types = {','.join(self.bead_types)} ({self.sources.get('bead_types')})",
            f"tracker = {self.tracker} ({self.sources.get('tracker')})",
            f"answers = {self.answers} ({self.sources.get('answers')})",
            f"owner = {self.owner or '(none)'} ({self.sources.get('owner')})",
        ]


def _dir(prefix: str) -> str:
    return prefix if prefix.endswith("/") else prefix + "/"


def strictest_enforce(repo: Path) -> tuple[str, str]:
    """enforce is the one value where first-hit-wins is wrong: the stricter level applies.

    A person's `block` in /config must not be loosened by a repo's `warn`, and a repo that
    asks for `block` must not be loosened by a person's saved default `warn`. Turning loom off
    for one repo is an override (logged, scoped, expiring), not a setting.
    """
    env = env_options()
    person = ("/config", env) if env else ("/config (cached by hook)", cached_options(repo))
    found: list[tuple[str, str]] = []
    for source, layer in (person, ("repo [tool.loom]", repo_config(repo))):
        value = str(layer.get("enforce", "")).strip().lower()
        if value in ENFORCE_LEVELS:
            found.append((value, source))
    if not found:
        return DEFAULTS["enforce"], "default"
    return max(found, key=lambda item: ENFORCE_LEVELS.index(item[0]))


def strictest_answers(repo: Path) -> tuple[str, str]:
    """`answers` = ask | suggest | overnight; ask is the default and the stricter value of
    /config and the repo applies, like enforce, so neither side can quietly loosen the other."""
    env = env_options()
    person = ("/config", env) if env else ("/config (cached by hook)", cached_options(repo))
    found = [
        (str(layer.get("answers", "")).strip().lower(), source)
        for source, layer in (person, ("repo [tool.loom]", repo_config(repo)))
    ]
    found = [item for item in found if item[0] in ANSWERS_LEVELS]
    if not found:
        return "ask", "default"
    return max(found, key=lambda item: ANSWERS_LEVELS.index(item[0]))


def settings(repo: Path) -> Settings:
    sources: dict[str, str] = {}

    def pick(key: str) -> object:
        value, sources[key] = resolve(repo, key)
        return value

    enforce, sources["enforce"] = strictest_enforce(repo)
    answers, sources["answers"] = strictest_answers(repo)
    owner = str(repo_config(repo).get("owner", "")).strip()
    sources["owner"] = "repo [tool.loom]" if owner else "default"
    return Settings(
        enforce=enforce,
        watch=tuple(_split(pick("watch"))),
        bead_types=tuple(_split(pick("bead_types"))),
        sources=sources,
        tracker=str(pick("tracker")).strip().lower() or "auto",
        answers=answers,
        owner=owner,
        generated=tuple(_split(repo_config(repo).get("generated", []))),
    )
