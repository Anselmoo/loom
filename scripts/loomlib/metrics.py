"""Run metrics: where a bead's added lines go, and how fast the product change starts.

Computed by Python from git and the loom records, so an agent sees the split at no token cost.
A bead's window is its claim commit C .. HEAD plus the uncommitted working tree; a bead's
`[lines]` and off-scope count only the files `scope.classify` attributes to it, and the run
line counts the whole window.

Pure functions (no git): category_of, split_numstat, pace, format_lines, format_pace.
Git and record readers sit below them. Contract for other code:
  record_for_close(repo, root, bead_id) -> {"lines": {...}, "pace": {...}}
  status_lines(repo, root, bead_id | None) -> list[str]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import tomllib
from pathlib import Path

from .common import LoomError
from .config import loom_root, repo_config
from .scope import classify, own_writes
from .scope import root_prefix as _root_prefix
from .scope import store_item as _store_item

CATEGORIES = ("code", "tests", "prose", "records")
DEFAULTS: dict[str, list[str]] = {
    "code": ["scripts/"],
    "tests": ["scripts/tests/"],
    "prose": ["skills/", "commands/", "agents/", "references/", "assets/"],
    "records": ["loom/"],  # the default root; categories() swaps in the configured root
}
LABEL_WIDTH = 7  # "lines  ", "run    ", "pace   "


# ---------------------------------------------------------------- pure


def category_of(path: str, cats: dict[str, list[str]]) -> str:
    """The category whose prefix matches longest; no match is "other"."""
    best, length = "other", -1
    for name, prefixes in cats.items():
        for prefix in prefixes:
            if path.startswith(prefix) and len(prefix) > length:
                best, length = name, len(prefix)
    return best


def _numstat_path(field: str) -> str:
    """The new path of a numstat entry: `a => b` and `dir/{a => b}/f` name the rename target."""
    brace = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", field)
    if brace:
        return (brace.group(1) + brace.group(3) + brace.group(4)).replace("//", "/")
    return field.split(" => ")[-1]


def split_numstat(text: str, cats: dict[str, list[str]]) -> dict[str, int]:
    """Added lines per category from `git diff --numstat` output; binary ("-") counts 0."""
    totals = {name: 0 for name in (*CATEGORIES, "other")}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, _deleted, path = parts
        totals[category_of(_numstat_path(path), cats)] += int(added) if added.isdigit() else 0
    return totals


def records_share(lines: dict[str, int]) -> float:
    """records / (code + tests + prose + records) in percent, one decimal; 0.0 with nothing added."""
    total = sum(lines.get(c, 0) for c in CATEGORIES)
    return round(100 * lines.get("records", 0) / total, 1) if total else 0.0


def test_code_ratio(lines: dict[str, int]) -> str:
    """tests / code added lines, two decimals; "-" when no code line was added."""
    code = lines.get("code", 0)
    return f"{lines.get('tests', 0) / code:.2f}" if code else "-"


test_code_ratio.__test__ = False  # type: ignore  # not a pytest test despite the name


def lead(claim_at: dt.datetime, first_product_at: dt.datetime | None, dirty_product: bool) -> int | str:
    """Minutes from claim to the first commit touching code, tests or prose."""
    if first_product_at is not None:
        return max(0, int((first_product_at - claim_at).total_seconds() // 60))
    return "in progress" if dirty_product else "not started"


def off_scope(changed: list[str], paths: list[str] | None, root_prefix: str) -> list[str] | str:
    """Changed files outside the bead's paths and outside the loom root; no paths is "n/a"."""
    if not paths:
        return "n/a"
    return sorted(f for f in changed if not f.startswith(root_prefix) and not any(f.startswith(p) for p in paths))


def pace(
    claim_at: dt.datetime,
    first_product_at: dt.datetime | None,
    dirty_product: bool,
    commits: int,
    closes: int,
    off: list[str] | str,
    lines: dict[str, int],
) -> dict[str, object]:
    return {
        "lead": lead(claim_at, first_product_at, dirty_product),
        "commits": commits,
        "closes": closes,
        "off_scope": off,
        "test_code": test_code_ratio(lines),
    }


def format_lines(label: str, lines: dict[str, int]) -> str:
    split = " · ".join(f"{c} {lines.get(c, 0)}" for c in CATEGORIES)
    return f"{label:<{LABEL_WIDTH}}{split} (records {records_share(lines)} %)"


def format_pace(p: dict[str, object]) -> str:
    lead_value = p["lead"]
    lead_text = f"{lead_value} min" if isinstance(lead_value, int) else str(lead_value)
    off = p["off_scope"]
    off_text = str(len(off)) if isinstance(off, list) else str(off)
    return (
        f"{'pace':<{LABEL_WIDTH}}lead {lead_text} · commits {p['commits']} · closes {p['closes']} · "
        f"off-scope {off_text} · test:code {p['test_code']}"
    )


# ---------------------------------------------------------------- git


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return out.stdout if out.returncode == 0 else ""


def _untracked_numstat(repo: Path) -> str:
    """Untracked files as numstat lines, since `git diff` does not list them; binary counts 0."""
    rows = []
    for rel in _git(repo, "ls-files", "--others", "--exclude-standard").splitlines():
        try:
            added = str(len((repo / rel).read_text(encoding="utf-8").splitlines()))
        except (UnicodeDecodeError, OSError):
            added = "-"
        rows.append(f"{added}\t0\t{rel}")
    return "\n".join(rows)


def window_numstat(repo: Path, base: str) -> str:
    """Numstat of base .. working tree, untracked files included."""
    return _git(repo, "diff", "--numstat", base) + "\n" + _untracked_numstat(repo)


def keep_rows(numstat: str, keep: set[str]) -> str:
    """Only the numstat rows whose (new) path is in `keep`; other lines are dropped."""
    rows = [line for line in numstat.splitlines() if len(line.split("\t")) == 3]
    return "\n".join(row for row in rows if _numstat_path(row.split("\t")[2]) in keep)


def changed_paths(numstat: str) -> list[str]:
    rows = (line.split("\t") for line in numstat.splitlines())
    return sorted({_numstat_path(r[2]) for r in rows if len(r) == 3})


def first_product_commit(repo: Path, base: str, cats: dict[str, list[str]]) -> dt.datetime | None:
    """Author time of the first commit after base that touches code, tests or prose."""
    log = _git(repo, "log", "--reverse", "--format=@%aI", "--numstat", f"{base}..HEAD")
    when: str | None = None
    for line in log.splitlines():
        if line.startswith("@"):
            when = line[1:]
            continue
        parts = line.split("\t")
        if len(parts) == 3 and when and category_of(_numstat_path(parts[2]), cats) in ("code", "tests", "prose"):
            return dt.datetime.fromisoformat(when)
    return None


# ---------------------------------------------------------------- records


def categories(repo: Path, root: Path | None = None) -> dict[str, list[str]]:
    """[metrics] in .loom.toml (or [tool.loom.metrics]), else the defaults.

    `records` defaults to the loom root's prefix (`root`, else the configured root), so a root
    named `design` counts `design/` as records; an explicit `records` list wins.

    Args:
        repo: the repository root.
        root: the loom root; None resolves it from the config.

    Returns:
        dict[str, list[str]]: category -> path prefixes, one entry per CATEGORIES name.
    """
    defaults = {**DEFAULTS, "records": [_root_prefix(repo, root or loom_root(repo, None))]}
    table = repo_config(repo).get("metrics")
    if not isinstance(table, dict):
        return defaults
    return {name: list(table.get(name, defaults[name])) for name in CATEGORIES}


def _record(root: Path, bead: str) -> dict | None:
    try:
        return tomllib.loads((root / "evidence" / bead / "record.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None


def _closes(item: dict, record: dict) -> int:
    """Close attempts: the record's [pace] closes that `close` stores, else the store's count,
    else the record's [close] runs, else 1 when closed."""
    stored = record.get("pace", {}).get("closes")
    if isinstance(stored, int):
        return stored
    if isinstance(item.get("closes"), int):
        return item["closes"]
    runs = record.get("close", {}).get("runs")
    if isinstance(runs, int):
        return runs
    return 1 if "after" in record else 0


def record_for_close(repo: Path, root: Path, bead_id: str) -> dict[str, dict]:
    """The `[lines]` and `[pace]` close stores, over the files `scope.classify` attributes.

    The bead's evidence folder counts as records; the tracker export close writes and the
    files outside the bead (unrelated dirty or untracked files) count nowhere.
    """
    record = _record(root, bead_id)
    if not record or "before" not in record:
        raise ValueError(f"no evidence record with a claim commit for {bead_id}")
    cats = categories(repo, root)
    base = record["before"]["sha"]
    item = _store_item(root, bead_id)
    found = classify(repo, root, {"bead": bead_id, **record}, item.get("paths"))
    evidence_prefix, _export = own_writes(repo, root, bead_id)
    keep = {*found.attributed, *(p for p in found.own if p.startswith(evidence_prefix))}
    numstat = keep_rows(window_numstat(repo, base), keep)
    lines = split_numstat(numstat, cats)
    dirty = split_numstat(keep_rows(window_numstat(repo, "HEAD"), keep), cats)
    commits = _git(repo, "rev-list", "--count", f"{base}..HEAD").strip()
    return {
        "lines": lines,
        "pace": pace(
            claim_at=dt.datetime.fromisoformat(record["before"]["at"]),
            first_product_at=first_product_commit(repo, base, cats),
            dirty_product=any(dirty[c] for c in ("code", "tests", "prose")),
            commits=int(commits or 0),
            closes=_closes(item, record),
            off=off_scope(found.attributed, item.get("paths"), _root_prefix(repo, root)),
            lines=lines,
        ),
    }


def run_base(root: Path) -> str | None:
    """Claim commit of the oldest bead of this run: the earliest [before] among the records."""
    folder = root / "evidence"
    found = []
    for path in sorted(folder.glob("*/record.toml")) if folder.is_dir() else []:
        record = _record(root, path.parent.name)
        if record and "before" in record:
            found.append((record["before"]["at"], record["before"]["sha"]))
    return min(found)[1] if found else None


def run_lines(repo: Path, root: Path) -> dict[str, int]:
    """Added lines per category from the oldest claim commit of the run to the working tree."""
    base = run_base(root)
    return split_numstat(window_numstat(repo, base) if base else "", categories(repo, root))


def status_lines(repo: Path, root: Path, bead_id: str | None) -> list[str]:
    run = format_lines("run", run_lines(repo, root))
    if not bead_id:
        return [run]
    data = record_for_close(repo, root, bead_id)
    return [format_lines("lines", data["lines"]), run, format_pace(data["pace"])]


def cmd_metrics(args: argparse.Namespace, repo: Path, root: Path) -> int:
    bead = args.bead
    if bead is None:
        from .claims import current_claim

        claim = current_claim(repo, root)
        bead = claim.get("bead") if claim and claim.get("mode") == "bead" else None
    if getattr(args, "html", False):
        from .metrics_page import write

        print(f"open: {write(repo, root).relative_to(repo).as_posix()}")
        return 0
    if args.json:
        data: dict[str, object] = {"bead": bead, "run": run_lines(repo, root)}
        if bead:
            data.update(_for_cli(repo, root, bead))
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    try:
        print("\n".join(status_lines(repo, root, bead)))
    except ValueError as error:
        raise LoomError(str(error)) from None
    return 0


def _for_cli(repo: Path, root: Path, bead: str) -> dict[str, dict]:
    try:
        return record_for_close(repo, root, bead)
    except ValueError as error:
        raise LoomError(str(error)) from None
