"""POC — not production code, may be deleted.

Hook entry points: `loom.py guard <event>` reads the hook JSON on stdin.

    session-start       status --brief as context. Never blocks.
    user-prompt-submit  one context line: the claimed bead and its acceptance command.
    pre-tool-use        Edit|Write|MultiEdit|NotebookEdit under `watch` need a claimed bead
                        with an open record; Bash `git commit` of watched files needs a closed,
                        passing record whose fingerprint matches what is committed.
    stop                an open, unclosed record blocks the end of the turn once per state
                        of the watched diff; stop_hook_active always passes.

enforce: off = silent, warn = message only (exit 0), block = exit 2 with the reason on stderr.
Overrides in <root>/overrides.toml let the action through and say so every time.
The guard reads files and git only; it never runs a command from a record.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import overrides
from .claims import current_claim, state_dir
from .common import LoomError, conflict_marker_lines, current_branch, repo_root, sh
from .config import Settings, loom_root, opted_in, remember_options, settings
from .coordination import binding, configuration, read_only, verify_index, verify_record
from .evidence import after_passes, existed_at, is_open, try_record

FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GIT_OPTS = r"(?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*"
GIT_COMMIT = re.compile(r"(^|[;&|(]\s*|\s)git" + GIT_OPTS + r"\s+commit\b")
GIT_STAGING = re.compile(r"(^|[;&|(]\s*|\s)git" + GIT_OPTS + r"\s+(add|rm|mv|stage|restore)\b")
COMMIT_ALL = re.compile(r"\scommit\b.*\s(-a\b|--all\b|-[a-zA-Z]*a[a-zA-Z]*\b)")
COMPOUND = re.compile(r"&&|\|\||;|\||\$\(|`")
# commit options that take a separate value; any other bare word after `commit` is a pathspec
VALUE_OPTS = {
    "-m",
    "--message",
    "-F",
    "--file",
    "-C",
    "-c",
    "--reuse-message",
    "--reedit-message",
    "--author",
    "--date",
    "--fixup",
    "--squash",
    "-t",
    "--template",
    "--trailer",
    "--cleanup",
    "-S",
    "--gpg-sign",
}


def commits_worktree(command: str) -> bool:
    """True unless the command is a plain `git commit` of what is already staged.

    The hook runs before the command, so `git add ... && git commit`, `git commit <paths>`
    and `git commit -a` would commit content that is not staged yet. In those cases the guard
    judges every watched file that differs from HEAD, by its working-tree content.
    """
    if COMMIT_ALL.search(" " + command) or GIT_STAGING.search(" " + command) or COMPOUND.search(command):
        return True
    try:
        words = shlex.split(command)
    except ValueError:
        return True
    if "commit" not in words:
        return True
    rest = words[words.index("commit") + 1 :]
    skip = False
    for word in rest:
        if skip:
            skip = False
        elif word in VALUE_OPTS:
            skip = True
        elif word == "--" or not word.startswith("-"):
            return True  # a pathspec
    return False


@dataclass
class Verdict:
    """What the guard decided: None means allow silently."""

    reason: str | None = None
    notice: str | None = None  # allowed, but say so (overrides, spike)


# ---------------------------------------------------------------- context


@dataclass
class Ctx:
    repo: Path
    root: Path
    cfg: Settings
    branch: str


def context(payload: dict) -> Ctx | None:
    start = Path(payload.get("cwd") or ".")
    try:
        repo = repo_root(start)
    except (LoomError, OSError):
        return None
    if not opted_in(repo):
        return None  # a repo that never asked for loom: the hooks stay silent and write nothing
    remember_options(repo)
    return Ctx(repo, loom_root(repo, None), settings(repo), current_branch(repo))


def _is_operator(token: str) -> bool:
    """True for a shell control token (`&&`, `;`, `|`, `(`, ...) that ends a simple command."""
    return bool(token) and all(c in "();&|" for c in token)


def _at(cwd: Path, arg: str) -> Path:
    """arg as a directory, relative to cwd unless absolute; `~` expands."""
    path = Path(os.path.expanduser(arg))
    return path if path.is_absolute() else cwd / path


def _git_commit_dir(words: list[str], cwd: Path) -> Path | None:
    """The directory a `git [-C <path>]... commit` simple command runs in, else None.

    Only git's own options before the subcommand count: `-C <path>` composes like git does,
    `-c <key=value>` takes a value, and `commit -C <commit>` names a message, not a repo.
    """
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]  # VAR=value prefixes
    if not words or words[0] != "git":
        return None
    where, index = cwd, 1
    while index < len(words) and words[index].startswith("-"):
        if words[index] in ("-C", "-c") and index + 1 < len(words):
            if words[index] == "-C":
                where = _at(where, words[index + 1])
            index += 2
        else:
            index += 1
    return where if index < len(words) and words[index] == "commit" else None


def commit_dirs(command: str, start: Path) -> list[Path]:
    """The directory of every `git commit` in a Bash command, in order; empty when none parses.

    Follows `cd <path>` between simple commands and `git -C <path>`; a relative path counts
    from start (the session cwd), then from any earlier `cd`. A plain commit runs in the
    current cwd, which is start unless a `cd` came before.
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    cwd, words, found = start, [], []
    for token in [*tokens, ";"]:
        if not _is_operator(token):
            words.append(token)
            continue
        if len(words) >= 2 and words[0] == "cd":
            cwd = _at(cwd, words[1])
        where = _git_commit_dir(words, cwd)
        if where is not None:
            found.append(where)
        words = []
    return found


def _context_at(ctx: Ctx, where: Path) -> Ctx | None:
    """The context of the repo at where; the session context for its own repo or a path git cannot open.

    None for another repo that never opted in to loom: its commits are not ours to judge.
    """
    try:
        repo = repo_root(where)
    except (LoomError, OSError):
        return ctx
    if repo.resolve() == ctx.repo.resolve():
        return ctx
    if not opted_in(repo):
        return None
    return Ctx(repo, loom_root(repo, None), settings(repo), current_branch(repo))


def commit_contexts(ctx: Ctx, payload: dict, command: str) -> list[Ctx]:
    """One context per repo the command commits to, each with its own claim, record and index.

    A command the parser cannot read, or in which it finds no commit, is judged in the session
    repo, as is a path git cannot open (that commit then fails by itself).
    """
    targets: list[Ctx] = []
    for where in commit_dirs(command, Path(payload.get("cwd") or ".")) or [ctx.repo]:
        target = _context_at(ctx, where)
        if target is not None and all(t.repo.resolve() != target.repo.resolve() for t in targets):
            targets.append(target)
    return targets


def judge_commits(ctx: Ctx, payload: dict, command: str) -> tuple[Ctx, Verdict]:
    """decide_commit for every repo the command commits to; the strictest one is reported.

    A reason in a repo that blocks comes first, then any reason, then a notice, else the
    first repo's silent allow.
    """
    judged = [(target, decide_commit(target, command)) for target in commit_contexts(ctx, payload, command)]
    if not judged:
        return ctx, Verdict()  # every commit goes to a repo that never opted in
    for wanted in (
        lambda t, v: bool(v.reason) and t.cfg.enforce == "block",
        lambda t, v: bool(v.reason),
        lambda t, v: bool(v.notice),
    ):
        for target, verdict in judged:
            if wanted(target, verdict):
                return target, verdict
    return judged[0]


def relative(ctx: Ctx, file_path: str) -> str | None:
    path = Path(file_path)
    if not path.is_absolute():
        path = ctx.repo / path
    try:
        return path.resolve().relative_to(ctx.repo.resolve()).as_posix()
    except ValueError:
        return None  # outside the repo: never ours to guard


def in_loom_root(ctx: Ctx, rel: str) -> bool:
    root = ctx.root.relative_to(ctx.repo).as_posix().rstrip("/") + "/"
    return rel.startswith(root)


def shared_document(ctx: Ctx, rel: str | None) -> bool:
    """True for a path in the loom root that coordination manages, with case ignored."""
    if rel is None:
        return False
    root = ctx.root.relative_to(ctx.repo).as_posix().rstrip("/").casefold() + "/"
    folded = rel.casefold()
    return folded.startswith(root) and read_only(folded[len(root) :])


def guarded(ctx: Ctx, rel: str | None) -> bool:
    return rel is not None and not in_loom_root(ctx, rel) and ctx.cfg.watched(rel)


def fix(bead: str | None) -> str:
    return f"/loom:loom-claim {bead or '<bead id>'}"


# ---------------------------------------------------------------- decisions


def protected_dirs(ctx: Ctx) -> list[Path]:
    """Claims, their seals and hook memory live here; only loom.py writes them.

    `<root>/.state/`, this checkout's `.git` (a folder, or the file of a linked worktree) and
    git's common dir, which holds the git dir of every checkout and so every seal
    (`<common>/loom/`, `<common>/worktrees/<name>/loom/`). Claude's edit tools have no business
    in a git dir, so the whole of it is refused.
    """
    dirs = [ctx.root / ".state", ctx.repo / ".git"]
    for flag in ("--absolute-git-dir", "--git-common-dir"):
        found = sh(["git", "rev-parse", flag], ctx.repo, check=False)
        if found:
            path = Path(found)
            dirs.append(path if path.is_absolute() else ctx.repo / path)
    return [d.resolve() for d in dirs]


def in_state(ctx: Ctx, file_path: str | None) -> bool:
    """True when file_path is inside a protected folder, compared on the absolute path with case
    ignored: on a case-insensitive disk (the macOS default) `loom/.STATE/` or a repo path spelled
    `/USERS/...` is the same folder, and a case-sensitive disk only gets stricter."""
    if not file_path:
        return False
    path = Path(file_path)
    if not path.is_absolute():
        path = ctx.repo / path
    resolved = path.resolve()
    # any `.git` (folder or worktree pointer file) or `.state` part, in any checkout and any case:
    # that covers every git dir and seal, and every claim folder, without listing checkouts
    if {part.casefold() for part in (*path.parts, *resolved.parts)} & {".git", ".state"}:
        return True
    target = str(resolved).casefold()
    for folder in protected_dirs(ctx):
        base = str(folder).casefold()
        if target == base or target.startswith(base.rstrip(os.sep) + os.sep):
            return True
    return False


def decide_edit(ctx: Ctx, rel: str | None, target: str | None = None) -> Verdict:
    if in_state(ctx, target if target is not None else rel):
        return Verdict(
            f"loom: {rel or target} is loom's own state or a git dir (claims and their seals); "
            f"only loom.py and git write there. "
            f"Claim with {fix(None)}, close with /loom:loom-close <id>"
        )
    if shared_document(ctx, rel):
        try:
            if configuration(ctx.repo) is not None:
                return Verdict("loom: shared coordination documents are read-only; update the source and sync")
        except LoomError as exc:
            return Verdict(f"loom: {exc}")
    if not guarded(ctx, rel):
        return Verdict()
    try:
        binding(ctx.repo, ctx.root)
    except LoomError as exc:
        return Verdict(f"loom: {exc}")
    override = overrides.matching(ctx.root, rel, ctx.branch)
    if override:
        return Verdict(notice=f"loom override: {rel} allowed by {override.describe()}")
    claim = current_claim(ctx.repo, ctx.root)
    if not claim:
        return Verdict(
            f"loom: {rel} is under watch and no bead is claimed on {ctx.branch}. Claim one first: {fix(None)}"
        )
    try:
        verify_record(ctx.repo, ctx.root, claim)
    except LoomError as exc:
        return Verdict(f"loom: {exc}")
    bead = str(claim.get("bead", ""))
    if claim.get("mode") == "spike":
        return Verdict()
    if not claim.get("acceptance"):
        return Verdict(f"loom: {bead} has no acceptance command. Set it in bd, then {fix(bead)}")
    record = try_record(ctx.root, bead)
    if record is None:
        return Verdict(f"loom: {bead} is claimed but has no evidence record. Run {fix(bead)}")
    try:
        verify_record(ctx.repo, ctx.root, record)
    except LoomError as exc:
        return Verdict(f"loom: {exc}")
    if "park" in record:
        return Verdict(f"loom: {bead} is parked. Resume it with {fix(bead)}")
    return Verdict()


def files_to_commit(ctx: Ctx, command: str) -> list[str]:
    staged = sh(["git", "diff", "--cached", "--name-only"], ctx.repo, check=False).splitlines()
    if commits_worktree(command):
        staged += sh(["git", "diff", "--name-only"], ctx.repo, check=False).splitlines()
        staged += sh(["git", "ls-files", "--others", "--exclude-standard"], ctx.repo, check=False).splitlines()
    return sorted({p for p in staged if p})


def content_of(ctx: Ctx, path: str, include_worktree: bool) -> str:
    """The blob git would commit for path: index entry, or the worktree file with -a."""
    if include_worktree:
        from .common import blob_of

        return blob_of(ctx.repo, path)
    entry = sh(["git", "ls-files", "-s", "--", path], ctx.repo, check=False)
    return entry.split()[1] if entry else "deleted"


def added_then_removed(ctx: Ctx, path: str, content: str, covered: dict[str, str], bases: list[str]) -> bool:
    """True for the deletion of a file the branch added after the claim and removed again.

    Net of the claim's base nothing changed, so close never listed it. It counts only when no
    closed record saw the path and it is absent at every record's [before] sha.
    """
    if content != "deleted" or path in covered or not bases:
        return False
    return not any(not sha or existed_at(ctx.repo, sha, path) for sha in bases)


def decide_commit(ctx: Ctx, command: str) -> Verdict:
    files = files_to_commit(ctx, command)
    from .scope import root_prefix

    store = f"{root_prefix(ctx.repo, ctx.root)}work/store.jsonl"
    if store in files:
        # A plain commit uses the index. A compound or path commit may use either tree.
        staged = subprocess.run(
            ["git", "show", f":{store}"], cwd=ctx.repo, capture_output=True, text=True, check=False
        ).stdout
        candidates = [("index", staged)]
        if commits_worktree(command) and (ctx.repo / store).is_file():
            candidates.append(("worktree", (ctx.repo / store).read_text(encoding="utf-8")))
        for location, text in candidates:
            lines = conflict_marker_lines(text)
            if lines:
                nums = ", ".join(map(str, lines))
                return Verdict(
                    f"loom: {store} has Git conflict markers in the {location} at lines {nums}; resolve the merge"
                )
    try:
        verify_index(ctx.repo, ctx.root, commits_worktree(command))
    except LoomError as exc:
        return Verdict(f"loom: {exc}")
    watched = [p for p in files if guarded(ctx, p)]
    if not watched:
        return Verdict()
    unlocked = [p for p in watched if not overrides.matching(ctx.root, p, ctx.branch)]
    if not unlocked:
        return Verdict(notice=f"loom override: commit of {len(watched)} watched file(s) allowed by override")
    claim = current_claim(ctx.repo, ctx.root)
    if not claim:
        return Verdict(f"loom: this commit changes {unlocked[0]} (watched) and no bead is claimed. {fix(None)}")
    try:
        verify_record(ctx.repo, ctx.root, claim)
    except LoomError as exc:
        return Verdict(f"loom: {exc}")
    if claim.get("mode") == "spike":
        return Verdict(
            f"loom: {claim['bead']} is a spike; its watched changes are not committed. "
            f"Revert them, or turn the spike into a bead with {fix(claim['bead'])}"
        )
    with_worktree = commits_worktree(command)
    beads: list[str] = [str(b) for b in claim.get("beads") or [claim.get("bead", "")]]
    merge_head = sh(["git", "rev-parse", "--git-path", "MERGE_HEAD"], ctx.repo, check=False)
    merging = bool(merge_head) and (ctx.repo / merge_head).exists()
    covered: dict[str, str] = {}
    bases: list[str] = []
    problems: list[str] = []
    for bead in beads:
        record = try_record(ctx.root, bead)
        if not record or "after" not in record:
            problems.append(f"{bead} is not closed: /loom:loom-close {bead}")
            continue
        try:
            verify_record(ctx.repo, ctx.root, record)
        except LoomError as exc:
            problems.append(f"{bead}: {exc}")
            continue
        if not after_passes(record):
            problems.append(f"{bead} closed with a failing after state")
            continue
        seen = dict(item.rsplit(":", 1) for item in record["after"].get("fingerprint", []))
        for path, blob in seen.items():
            covered.setdefault(path, blob)
        bases.append(str(record.get("before", {}).get("sha", "")))
    if len(beads) == 1 and not merging and problems:
        return Verdict(f"loom: commit blocked: {problems[0]}")
    uncovered = [
        p
        for p in unlocked
        if covered.get(p) != (content := content_of(ctx, p, with_worktree))
        and not added_then_removed(ctx, p, content, covered, bases)
    ]
    if uncovered:
        hint = problems[0] if problems else f"close again: /loom:loom-close {claim['bead']}"
        return Verdict(
            f"loom: commit blocked: {uncovered[0]} differs from what a closed, passing "
            f"record of {', '.join(beads)} saw. {hint}"
        )
    return Verdict()


def watched_diff_key(ctx: Ctx) -> str:
    pathspec = [w for w in ctx.cfg.watch]
    diff = sh(["git", "diff", "HEAD", "--", *pathspec], ctx.repo, check=False)
    untracked = sh(["git", "ls-files", "--others", "--exclude-standard", "--", *pathspec], ctx.repo, check=False)
    return hashlib.sha256((diff + "\n--\n" + untracked).encode()).hexdigest()


def decide_stop(ctx: Ctx, payload: dict) -> Verdict:
    if payload.get("stop_hook_active"):
        return Verdict()  # we already blocked once in this turn: let it end
    claim = current_claim(ctx.repo, ctx.root)
    if not claim or claim.get("mode") == "spike":
        return Verdict()
    bead = claim["bead"]
    if not is_open(try_record(ctx.root, bead)):
        return Verdict()
    memory = state_dir(ctx.root) / f"stop-{ctx.branch.replace('/', '__')}.txt"
    key = f"{bead}:{watched_diff_key(ctx)}"
    if memory.is_file() and memory.read_text(encoding="utf-8").strip() == key:
        return Verdict()  # nothing new since the last reminder: a long CI wait stops quietly
    memory.write_text(key + "\n", encoding="utf-8")
    return Verdict(
        f"loom: {bead} has an open evidence record that is not closed. Close or park the "
        f"bead before ending: /loom:loom-close {bead}  (or /loom:loom-close park {bead} <reason>)"
    )


# ---------------------------------------------------------------- output


def emit(ctx: Ctx, event: str, verdict: Verdict) -> int:
    level = ctx.cfg.enforce
    if level == "off":
        return 0
    if verdict.notice:
        print(json.dumps({"systemMessage": verdict.notice}))
        return 0
    if not verdict.reason:
        return 0
    if level == "warn":
        print(json.dumps({"systemMessage": f"[warn] {verdict.reason}"}))
        return 0
    print(verdict.reason, file=sys.stderr)
    return 2


def metric_lines(ctx: Ctx) -> list[str]:
    """status_lines for the claimed bead (run line only without one); an error is one line."""
    from .metrics import status_lines

    try:
        claim = current_claim(ctx.repo, ctx.root)
        bead = claim.get("bead") if claim and claim.get("mode") == "bead" else None
        return status_lines(ctx.repo, ctx.root, bead)
    except Exception as error:  # noqa: BLE001 - metrics print only, they never block
        return [f"loom metrics: {type(error).__name__}: {error}"]


def progress_lines(ctx: Ctx) -> list[str]:
    """The progress and streams lines; an error is one line, like metric_lines."""
    from .progress import hook_lines

    return hook_lines(ctx.repo, ctx.root)


def session_start(ctx: Ctx) -> int:
    from .status import brief_lines

    if ctx.cfg.enforce != "off":
        lines = progress_lines(ctx) + brief_lines(ctx.repo, ctx.root) + metric_lines(ctx)
        if lines:
            print("\n".join(lines))
    return 0


def user_prompt(ctx: Ctx) -> int:
    if ctx.cfg.enforce == "off":
        return 0
    claim = current_claim(ctx.repo, ctx.root)
    if not claim:
        return 0
    line = (
        f"loom: working on {claim['bead']} ({claim.get('title', '')}) as {claim.get('mode', 'bead')}; "
        f"acceptance: `{claim.get('acceptance') or 'none yet'}`"
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": line}}))
    return 0


def run(event: str, stdin_text: str) -> int:
    """Never fail open in silence: an unexpected error is loud, and blocks in block mode."""
    try:
        return _run(event, stdin_text)
    except Exception as error:  # noqa: BLE001 - the guard's last line of defence
        msg = (
            f"loom guard error in {event}: {type(error).__name__}: {error}. "
            f"The guard could not decide; fix the cause (e.g. a broken pyproject.toml)."
        )
        if event in ("session-start", "user-prompt-submit"):
            print(msg)
            return 0
        enforce = os.environ.get("LOOM_OPTION_ENFORCE") or os.environ.get("CLAUDE_PLUGIN_OPTION_ENFORCE", "")
        if enforce.strip().lower() == "block":
            print(msg, file=sys.stderr)
            return 2
        print(json.dumps({"systemMessage": f"[warn] {msg}"}))
        return 0


def _run(event: str, stdin_text: str) -> int:
    try:
        payload = json.loads(stdin_text) if stdin_text.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    ctx = context(payload)
    if ctx is None:
        return 0  # not a git repo, or one that never opted in: nothing to enforce
    if event == "session-start":
        return session_start(ctx)
    if event == "user-prompt-submit":
        return user_prompt(ctx)
    if event == "stop":
        verdict = decide_stop(ctx, payload)
        if ctx.cfg.enforce != "off" and not verdict.reason and not verdict.notice:
            print(json.dumps({"systemMessage": "\n".join(progress_lines(ctx) + metric_lines(ctx))}))
            return 0
        return emit(ctx, event, verdict)
    if event == "pre-tool-use":
        tool = payload.get("tool_name", "")
        tool_input = payload.get("tool_input") or {}
        if tool in FILE_TOOLS:
            target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
            return emit(ctx, event, decide_edit(ctx, relative(ctx, target) if target else None, target))
        command = str(tool_input.get("command", ""))
        if tool == "Bash" and GIT_COMMIT.search(" " + command):
            target, verdict = judge_commits(ctx, payload, command)
            return emit(target, event, verdict)
        return 0
    print(f"loom guard: unknown event {event!r}", file=sys.stderr)
    return 1


def cmd_guard(args, repo_unused, root_unused) -> int:  # noqa: ARG001 - cli signature
    return run(args.event, sys.stdin.read())
