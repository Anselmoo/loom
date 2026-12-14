"""Progress and parallel streams the user sees without asking.

Pure functions (no git, plain dicts): bar, closed_since_stop, progress_line, annotate,
format_age, streams_lines. Thin readers below them collect the tracker, the evidence records
and every worktree's claim. Contract for other code:
  progress_for(repo, root) -> str           the `progress` line
  streams_for(repo, root) -> list[str]      one `streams` line per claimed worktree
  statusline(stdin_json) -> str             one short line for Claude Code's statusLine; never raises

"Stop in N" counts closed beads towards the next report to the owner: every `[metrics]
stop_every` closes (default 6), the line ends with `STOP: report to the owner`.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import subprocess
import sys
import tomllib
from pathlib import Path

FULL, EMPTY, WARN = "█", "░", "⚠"
BAR_CELLS = 20
STATUS_CELLS = 6
STOP_EVERY = 6
IDLE_MIN = 30
LABEL_WIDTH = 10  # "progress  ", "streams   "


# ---------------------------------------------------------------- pure


def bar(done: int, total: int, cells: int) -> str:
    """A bar of `cells` characters, filled in proportion to done/total.

    Any progress fills at least one cell, and the bar is full only when done == total;
    total 0 is an empty bar.
    """
    if total <= 0:
        return EMPTY * cells
    filled = cells if done >= total else min(cells - 1, math.ceil(cells * max(0, done) / total))
    return FULL * filled + EMPTY * (cells - filled)


def closed_since_stop(closed: int, stop_every: int) -> int:
    """Closes since the last report: closed modulo stop_every, but a full round (6, 12, ...) is due."""
    if closed <= 0:
        return 0
    return closed % stop_every or stop_every


def _stop_text(stop_every: int, since: int) -> str:
    left = max(0, stop_every - since)
    return f"stop in {left}" + (" · STOP: report to the owner" if left == 0 else "")


def progress_line(beads: list[dict], stop_every: int, closed_since_stop: int) -> str:
    """`progress  <bar> closed/total closed · parked · claimed · closed, unmerged · stop in N`.

    beads are tracker dicts: status closed counts as closed, in_progress as claimed; `parked`
    and `unmerged` are marks set by annotate from the evidence records.
    """
    total = len(beads)
    closed = sum(b.get("status") == "closed" for b in beads)
    claimed = sum(b.get("status") == "in_progress" for b in beads)
    parked = sum(bool(b.get("parked")) and b.get("status") != "closed" for b in beads)
    unmerged = sum(bool(b.get("unmerged")) and b.get("status") != "closed" for b in beads)
    return (
        f"{'progress':<{LABEL_WIDTH}}{bar(closed, total, BAR_CELLS)} {closed}/{total} closed · "
        f"{parked} parked · {claimed} claimed · {unmerged} closed, unmerged · "
        f"{_stop_text(stop_every, closed_since_stop)}"
    )


def annotate(beads: list[dict], records: dict[str, dict]) -> list[dict]:
    """Copies of beads marked `parked` (record has [park]) and `unmerged` (record has [after]
    while the tracker does not say closed: closed on a branch, not merged yet)."""
    marked = []
    for bead in beads:
        record = records.get(str(bead.get("id")), {})
        closed = bead.get("status") == "closed"
        marked.append({**bead, "parked": "park" in record, "unmerged": "after" in record and not closed})
    return marked


def format_age(minutes: int) -> str:
    """45m, 2h05m, 3d04h."""
    minutes = max(0, int(minutes))
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 24 * 60:
        return f"{minutes // 60}h{minutes % 60:02d}m"
    return f"{minutes // (24 * 60)}d{minutes % (24 * 60) // 60:02d}h"


def streams_lines(rows: list[dict]) -> list[str]:
    """One line per claimed worktree: `drift <n>` product files changed since the claim's base
    (product files changed since the claim's base), then `⚠ idle <age>` after IDLE_MIN minutes without a change.

    A row holds branch, bead, age_min, lead (text), closes, drift (int, None when unknown) and
    idle_min (None when unknown); an unknown drift shows as `drift -`.
    """
    lines = []
    for row in rows:
        drift = row.get("drift")
        line = (
            f"{'streams':<{LABEL_WIDTH}}{row['branch']}  {row['bead']}  claimed {format_age(row['age_min'])} · "
            f"lead {row['lead']} · closes {row['closes']} · drift {'-' if drift is None else drift}"
        )
        idle = row.get("idle_min")
        if idle is not None and idle >= IDLE_MIN:
            line += f" · {WARN} idle {format_age(idle)}"
        lines.append(line)
    return lines


# ---------------------------------------------------------------- readers


def _git(cwd: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return out.stdout if out.returncode == 0 else ""


def stop_every(repo: Path) -> int:
    """`[metrics] stop_every` from the repo config; anything but a positive int is the default 6."""
    from .config import repo_config

    table = repo_config(repo).get("metrics")
    value = table.get("stop_every") if isinstance(table, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else STOP_EVERY


def _records(root: Path) -> dict[str, dict]:
    from .metrics import _record

    folder = root / "evidence"
    found = {}
    for path in sorted(folder.glob("*/record.toml")) if folder.is_dir() else []:
        record = _record(root, path.parent.name)
        if record is not None:
            found[path.parent.name] = record
    return found


def _file_store_beads(repo: Path, root: Path) -> list[dict] | None:
    """all_beads for the file tracker without settings(), whose five git calls per lookup cost the
    status line ~100 ms; None when the tracker resolves to bd (then all_beads decides)."""
    import shutil

    from .beads import _as_bead, _exports, _store
    from .config import resolve

    mode, _ = resolve(repo, "tracker")
    if mode not in ("auto", "file") or (mode == "auto" and shutil.which("bd")):
        return None
    found = {item["id"]: _as_bead(item) for item in _store(root)}
    for export in _exports(repo, root):
        if export.is_file():
            for line in export.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    found.setdefault(entry.get("id"), entry)
            break
    return list(found.values())


def _tracker_beads(repo: Path, root: Path) -> list[dict]:
    from .beads import all_beads

    beads = _file_store_beads(repo, root)
    return annotate(all_beads(repo, root) if beads is None else beads, _records(root))


def progress_for(repo: Path, root: Path) -> str:
    every = stop_every(repo)
    beads = _tracker_beads(repo, root)
    closed = sum(b.get("status") == "closed" for b in beads)
    return progress_line(beads, every, closed_since_stop(closed, every))


def worktrees(repo: Path) -> list[tuple[Path, str]]:
    """(path, branch) of every worktree on a branch, from `git worktree list --porcelain`."""
    found, path = [], None
    for line in _git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree ") :])
        elif line.startswith("branch refs/heads/") and path is not None:
            found.append((path, line[len("branch refs/heads/") :]))
    return found


def _worktree_root(repo: Path, root: Path, worktree: Path) -> Path:
    try:
        return worktree / root.resolve().relative_to(repo.resolve())
    except ValueError:
        return root


def read_claim(repo: Path, root: Path, worktree: Path, branch: str) -> dict | None:
    """The claim TOML of a worktree's branch, read directly.

    claims.current_claim checks the seal, but the seal lives in each checkout's own git dir and
    current_claim only looks at the branch of `repo`; for a display of other worktrees the claim
    file is read as is. A display, never a permission.
    """
    from .claims import claim_path

    path = claim_path(_worktree_root(repo, root, worktree), branch)
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None


def _minutes(since: dt.datetime, now: dt.datetime) -> int:
    return int((now - since).total_seconds() // 60)


def _parse_at(text: object) -> dt.datetime | None:
    try:
        when = dt.datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.UTC)


def _last_change(worktree: Path) -> dt.datetime | None:
    """The newest of the HEAD commit time and the mtime of each changed or untracked path."""
    stamps = []
    commit = _git(worktree, "log", "-1", "--format=%ct").strip()
    if commit.isdigit():
        stamps.append(int(commit))
    for line in _git(worktree, "status", "--porcelain").splitlines():
        rel = line[3:].split(" -> ")[-1].strip('"')
        try:
            stamps.append(int((worktree / rel).stat().st_mtime))
        except OSError:
            continue
    return dt.datetime.fromtimestamp(max(stamps), dt.UTC) if stamps else None


def _lead_text(worktree: Path, wt_root: Path, claim: dict, record: dict | None) -> str:
    from .metrics import categories, first_product_commit, lead, split_numstat, window_numstat

    if claim.get("mode") == "spike":
        return "spike"
    if not record or "before" not in record:
        return "-"
    cats = categories(worktree, wt_root)
    dirty = split_numstat(window_numstat(worktree, "HEAD"), cats)
    value = lead(
        dt.datetime.fromisoformat(record["before"]["at"]),
        first_product_commit(worktree, record["before"]["sha"], cats),
        any(dirty[c] for c in ("code", "tests", "prose")),
    )
    return f"{value} min" if isinstance(value, int) else str(value)


def _drift_base(worktree: Path, record: dict | None) -> str | None:
    """The claim's base, where drift is counted from.

    The record's [before] sha, else the merge-base with main or master.
    """
    if record and record.get("before", {}).get("sha"):
        return str(record["before"]["sha"])
    for default in ("main", "master"):
        base = _git(worktree, "merge-base", "HEAD", default).strip()
        if base:
            return base
    return None


def drift(worktree: Path, wt_root: Path, record: dict | None) -> int | None:
    """Product files changed since the claim's base, working tree and untracked files included.

    Product = watched paths (Settings.watched) outside the loom root and outside the metrics
    `tests` category, the classification the guard and metrics already use. None without a base.
    """
    from .config import settings
    from .metrics import _root_prefix, categories, category_of, changed_paths, window_numstat

    base = _drift_base(worktree, record)
    if base is None:
        return None
    cfg, cats = settings(worktree), categories(worktree, wt_root)
    loom_prefix = _root_prefix(worktree, wt_root)
    return sum(
        cfg.watched(path) and not path.startswith(loom_prefix) and category_of(path, cats) != "tests"
        for path in changed_paths(window_numstat(worktree, base))
    )


def stream_rows(repo: Path, root: Path, now: dt.datetime | None = None) -> list[dict]:
    """One row per worktree whose branch has a claim, in `git worktree list` order."""
    from .metrics import _closes, _record, _store_item

    now = now or dt.datetime.now(dt.UTC)
    rows = []
    for worktree, branch in worktrees(repo):
        claim = read_claim(repo, root, worktree, branch)
        if not claim or not claim.get("bead"):
            continue
        bead = str(claim["bead"])
        wt_root = _worktree_root(repo, root, worktree)
        record = _record(wt_root, bead)
        claimed_at = _parse_at(claim.get("at"))
        last = max([t for t in (_last_change(worktree), claimed_at) if t is not None], default=None)
        rows.append(
            {
                "branch": branch,
                "bead": bead,
                "age_min": _minutes(claimed_at, now) if claimed_at else 0,
                "lead": _lead_text(worktree, wt_root, claim, record),
                "closes": _closes(_store_item(wt_root, bead), record or {}),
                "drift": drift(worktree, wt_root, record),
                "idle_min": _minutes(last, now) if last else None,
            }
        )
    return rows


def streams_for(repo: Path, root: Path) -> list[str]:
    return streams_lines(stream_rows(repo, root))


def hook_lines(repo: Path, root: Path) -> list[str]:
    """progress and streams for the hooks; an error is one line, never an exception."""
    try:
        return [progress_for(repo, root), *streams_for(repo, root)]
    except Exception as error:  # noqa: BLE001 - progress prints only, it never blocks
        return [f"loom progress: {type(error).__name__}: {error}"]


def _parallel(repo: Path, root: Path) -> int:
    return sum(read_claim(repo, root, worktree, branch) is not None for worktree, branch in worktrees(repo))


def statusline(stdin_json: str) -> str:
    """`loom <bar> closed/total · N parallel · stop in N` for the repo Claude Code works in.

    Reads workspace.current_dir (else cwd) from the statusLine JSON. Prints nothing for bad
    JSON, a folder outside git or a repo without a loom root; never raises. No metrics, no
    network: the tracker, the record folders and one `git worktree list`.
    """
    try:
        from .common import repo_root
        from .config import loom_root

        payload = json.loads(stdin_json)
        folder = (payload.get("workspace") or {}).get("current_dir") or payload.get("cwd")
        if not folder:
            return ""
        repo = repo_root(Path(folder))
        root = loom_root(repo, None)
        if not root.is_dir():
            return ""
        every = stop_every(repo)
        beads = _tracker_beads(repo, root)
        closed = sum(b.get("status") == "closed" for b in beads)
        return (
            f"loom {bar(closed, len(beads), STATUS_CELLS)} {closed}/{len(beads)} · "
            f"{_parallel(repo, root)} parallel · {_stop_text(every, closed_since_stop(closed, every))}"
        )
    except Exception:  # noqa: BLE001 - a status line prints nothing rather than an error
        return ""


def cmd_statusline(args: object, repo: object, root: object) -> int:  # noqa: ARG001 - cli signature
    """Read stdin as bytes and write UTF-8 bytes, so neither a bad byte nor an ASCII locale raises."""
    try:
        line = statusline(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        if line:
            sys.stdout.buffer.write((line + "\n").encode("utf-8"))
            sys.stdout.flush()
    except Exception:  # noqa: BLE001 - a status line prints nothing rather than an error
        pass
    return 0
