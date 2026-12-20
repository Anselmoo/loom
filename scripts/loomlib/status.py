"""POC — not production code, may be deleted.

One screen of state, always ending on the exact next command.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import tomllib
from pathlib import Path

from . import overrides
from .claims import current_claim
from .common import current_branch, sh
from .config import repo_config, settings

TRACE_HINT = "/loom:loom-trace"
CLAIM_TIME = "%Y-%m-%dT%H:%M:%SZ"
BUDGETS = {"trivial": ("budget_trivial", 30), "normal": ("budget_normal", 120), "one-way door": ("budget_oneway", 240)}


def fix_on_fix(repo: Path, record: dict, days: int) -> list[str]:
    """Commits typed fix after the close that touch a file the bead changed, within `days`."""
    after = record.get("after")
    if not after or not after.get("actual_files"):
        return []
    log = sh(
        [
            "git",
            "log",
            f"{after['sha']}..HEAD",
            f"--since={days} days ago",
            "--format=%h %s",
            "--",
            *after["actual_files"],
        ],
        repo,
        check=False,
    )
    return [line for line in log.splitlines() if re.match(r"\w+ (fix|revert)(\(|:|!)", line)]


def records(root: Path) -> list[dict]:
    folder = root / "evidence"
    found = []
    for path in sorted(folder.glob("*/record.toml")) if folder.is_dir() else []:
        try:
            found.append(tomllib.loads(path.read_text(encoding="utf-8")))
        except tomllib.TOMLDecodeError:
            continue
    return found


def state_of(record: dict) -> str:
    if "park" in record:
        return "parked"
    if "verdict" in record:
        return f"verdict {record['verdict']['value']}"
    return "open" if "after" not in record else "closed"


def alerts(repo: Path, root: Path, days: int) -> list[str]:
    found = []
    for record in records(root):
        for hit in fix_on_fix(repo, record, days):
            found.append(f"{record['bead']}: {hit}  -> `loom.py pm new --trigger fix-on-fix --beads {record['bead']}`")
    return found


def watch_matches_nothing(repo: Path) -> list[str]:
    cfg = settings(repo)
    tracked = sh(["git", "ls-files"], repo, check=False).splitlines()
    if any(cfg.watched(p) for p in tracked):
        return []
    return [
        f"loom: watch {list(cfg.watch)} matches no tracked file; set [tool.loom] watch in "
        f"pyproject.toml or .loom.toml, or the plugin option"
    ]


def override_lines(root: Path) -> list[str]:
    now = overrides.utcnow()
    lines = []
    for entry in overrides.load(root):
        if entry.expiry() is None:
            lines.append(f"loom: INVALID override (no readable expires, never active): {entry.describe()}")
        elif entry.active(now):
            lines.append(f"loom: override active: {entry.describe()}")
    return lines


def brief_lines(repo: Path, root: Path, days: int = 14) -> list[str]:
    lines: list[str] = []
    claim = current_claim(repo, root)
    if claim:
        lines.append(
            f"loom: claimed on {current_branch(repo)}: {claim['bead']} ({claim.get('mode')}) "
            f"— acceptance `{claim.get('acceptance') or 'none'}`"
        )
    recs = records(root)
    open_beads = [r["bead"] for r in recs if state_of(r) == "open"]
    found = alerts(repo, root, days)
    if recs:
        lines.append(f"loom: {len(recs)} evidence record(s), {len(open_beads)} open, {len(found)} fix-on-fix alert(s)")
    lines += [f"loom: post-mortem due: {a}" for a in found]
    lines += override_lines(root)
    lines += watch_matches_nothing(repo)
    try:
        from .trace import build
        from .waiting import bundles, count_line

        g = build(repo, root)
        if g.loose:
            lines.append(f"loom: {len(g.loose)} loose end(s) in the chain -> {TRACE_HINT}")
        waiting = bundles(repo, root, g)
        if waiting:
            lines.append(f"loom: {count_line(waiting)} -> loom.py waiting")
    except Exception as error:  # status must never fail a session start
        lines.append(f"loom: trace skipped ({type(error).__name__}: {error})")
    return lines


def next_command(repo: Path, root: Path) -> str:
    if not (root / "BRIEF.md").is_file():
        return "/loom:loom"
    claim = current_claim(repo, root)
    if claim:
        from .waiting import bundles as waiting_bundles

        if any(b["urgent"] for b in waiting_bundles(repo, root)):
            return "/loom:loom-decide"  # the claimed bead waits on the owner: ask before closing
        record_file = root / "evidence" / claim["bead"] / "record.toml"
        if claim.get("mode") == "spike":
            return f"/loom:loom-claim {claim['bead']}   (turn the spike into a bead with a failing acceptance command)"
        if record_file.is_file() and "after" not in tomllib.loads(record_file.read_text(encoding="utf-8")):
            return f"/loom:loom-close {claim['bead']}"
    from .trace import build

    g = build(repo, root)
    kinds = {end["kind"] for end in g.loose}
    from .waiting import bundles

    if "question-unanswered" in kinds or "decision-review-open" in kinds or bundles(repo, root, g):
        return "/loom:loom-decide"
    if kinds:
        return TRACE_HINT
    ready = sh(["bd", "ready", "--limit", "1"], repo, check=False) if shutil.which("bd") and not claim else ""
    match = re.search(r"\b([a-z][a-z0-9]*-[a-z0-9.]+)\b", ready or "")
    return f"/loom:loom-claim {match.group(1) if match else '<bead id>'}"


DIRECT_BD = re.compile(r"\bbd (close|update\b[^\n]*--claim)")
# a line that forbids the command, or describes what a loom command does, is not an instruction
NEGATED = re.compile(r"\b(never|not|don't|do not|instead|only with|skips?)\b|/loom:", re.IGNORECASE)


def bd_close_warnings(repo: Path) -> list[str]:
    """agent files that tell agents to run `bd close` or `bd update --claim`."""
    found = []
    for name in ("CLAUDE.md", "AGENTS.md", ".beads/PRIME.md"):
        path = repo / name
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = DIRECT_BD.search(line)
            if match and not NEGATED.search(line):
                found.append(
                    f"warning: {name}:{number} tells agents to run `bd {match.group(1).split()[0]}` directly; "
                    "loom closes with /loom:loom-close and claims with /loom:loom-claim"
                )
    return found


def drift_line(repo: Path, root: Path) -> str:
    """`drift: <n> product files changed since <base>` for this checkout, `drift: none` for zero.

    The count and the base are the ones the `streams` lines use (progress.drift): the claimed
    bead's [before] sha, else the merge-base with main or master. The base shows as eight hex
    characters; without any base (no main, no master, no record) the line says `drift: unknown`.
    """
    from .metrics import _record
    from .progress import _drift_base, drift

    claim = current_claim(repo, root)
    record = _record(root, str(claim["bead"])) if claim and claim.get("bead") else None
    count, base = drift(repo, root, record), _drift_base(repo, record)
    if count is None or base is None:
        return "drift: unknown"
    return f"drift: {count} product files changed since {base[:8]}" if count else "drift: none"


def metric_lines(repo: Path, root: Path) -> list[str]:
    """The metric lines (`lines`, `run`, `pace`) of the claimed bead, the `run` line alone without a bead claim.

    A spike claim has no record to measure from, so it counts as no claim. A bead whose record
    cannot be measured shows one error line instead of failing the status.
    """
    from .metrics import status_lines

    claim = current_claim(repo, root)
    bead = claim.get("bead") if claim and claim.get("mode") == "bead" else None
    try:
        return status_lines(repo, root, bead)
    except Exception as error:  # noqa: BLE001 - measures print only, they never fail status
        return [f"loom metrics: {type(error).__name__}: {error}"]


def weight_class(repo: Path, root: Path, bead_id: str) -> str:
    """`trivial`, `normal` or `one-way door` for a bead.

    A `chore` bead is trivial. Otherwise a bead whose requirement names, in its `source`, a
    decision with `door: one-way` is a one-way door. Every other bead, and a bead the chain does
    not know, is normal. Only a decision named directly by the requirement counts.
    """
    from .trace import build, ids_in

    graph = build(repo, root)
    bead = graph.beads.get(bead_id, {})
    if bead.get("issue_type") == "chore":
        return "trivial"
    for req_id in ids_in(bead.get("spec_id", "")):
        for cited in ids_in(graph.reqs.get(req_id, {}).get("source", "")):
            if graph.decisions.get(cited, {}).get("door", "").startswith("one-way"):
                return "one-way door"
    return "normal"


def budget_minutes(repo: Path, name: str) -> int:
    """The time limit in minutes for a weight class, from `[metrics] budget_<key>` or the default.

    The keys are `budget_trivial`, `budget_normal` and `budget_oneway`. A value that is not a
    whole number above zero (text, a float, a bool, zero or a negative) counts as unset.
    """
    key, default = BUDGETS[name]
    table = repo_config(repo).get("metrics")
    value = table.get(key) if isinstance(table, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else default


def span_text(minutes: int) -> str:
    """Whole minutes as `45m`, `2h` or `1h12m`."""
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest}m"
    return f"{hours}h{rest}m" if rest else f"{hours}h"


def budget_line(repo: Path, root: Path, now: dt.datetime | None = None) -> list[str]:
    """`budget: <elapsed> of <limit> (<class>)` for the claimed bead, with ` · over` past the limit.

    Elapsed runs from the claim's `at` time to `now` (default: the current UTC time), shown in
    whole minutes. The bead is over only when elapsed seconds exceed the limit, so a bead
    exactly at the limit is not over. A spike claim, no claim, or a claim without a readable
    time gives no line. The line only measures: it never changes the exit code.
    """
    claim = current_claim(repo, root)
    if not claim or claim.get("mode") != "bead" or not claim.get("bead"):
        return []
    try:
        started = dt.datetime.strptime(str(claim.get("at")), CLAIM_TIME).replace(tzinfo=dt.UTC)
    except ValueError:
        return []
    name = weight_class(repo, root, str(claim["bead"]))
    limit = budget_minutes(repo, name)
    elapsed = max(0, int(((now or dt.datetime.now(dt.UTC)) - started).total_seconds()))
    over = " · over" if elapsed > limit * 60 else ""
    return [f"budget: {span_text(elapsed // 60)} of {span_text(limit)} ({name}){over}"]


def budget_lines(repo: Path, root: Path) -> list[str]:
    """`budget_line`, or one error line instead of a failing status."""
    try:
        return budget_line(repo, root)
    except Exception as error:  # noqa: BLE001 - measures print only, they never fail status
        return [f"loom budget: {type(error).__name__}: {error}"]


def cmd_status(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if args.brief:
        for line in brief_lines(repo, root, args.days):
            print(line)
        return 0
    from .progress import hook_lines

    for line in hook_lines(repo, root):
        print(line)
    print(drift_line(repo, root))
    for line in metric_lines(repo, root):
        print(line)
    for line in budget_lines(repo, root):
        print(line)
    claim = current_claim(repo, root)
    print("settings: " + "; ".join(settings(repo).describe()))
    for warning in bd_close_warnings(repo):
        print(warning)
    print(
        f"branch {current_branch(repo)}; claimed: "
        f"{(claim['bead'] + ' (' + claim.get('mode', '') + ')') if claim else 'nothing'}"
    )
    recs = records(root)
    for record in recs:
        print(f"  {record['bead']:<14} {state_of(record):<18} {record.get('title', '')[:60]}")
    if not recs:
        print("  no evidence records yet")
    for alert in alerts(repo, root, args.days):
        print(f"post-mortem due: {alert}")
    for line in override_lines(root):
        print(line)
    for line in watch_matches_nothing(repo):
        print(line)
    try:
        from .trace import as_dict, build

        g = build(repo, root)
        data = as_dict(g)
        areas: dict[str, list[str]] = {}
        for row in data["matrix"]:
            mark = "ok" if row["beads"] and not row["loose"] else ("deferred" if row["deferred"] else "LOOSE")
            areas.setdefault(row["area"], []).append(f"{row['req']} {mark}")
        for area, items in sorted(areas.items()):
            print(f"area {area}: " + ", ".join(items))
        for end in data["loose_ends"]:
            print(f"LOOSE {end['kind']}: {end['id']}: {end['detail']}")
        from .waiting import bundles, text_lines

        waiting = bundles(repo, root, g)
        if waiting:
            print("\n".join(text_lines(waiting)))
    except Exception as error:
        print(f"trace skipped: {error}")
    print(f"next: {next_command(repo, root)}")
    return 0
