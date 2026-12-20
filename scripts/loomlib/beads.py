"""POC — not production code, may be deleted.

The one tracker interface. `tracker` = auto | bd | file: auto is bd when bd is on PATH,
else the built-in file store <root>/work/store.jsonl (id, title, type, status, description,
acceptance, spec_id). Store lines may also carry deps, notes and labels.
The bd backend reads through `bd ... --json`, else from the committed bd
export (<root>/work/beads.jsonl, then design/beads.jsonl), which the file backend reads but
never writes. Skills and commands call `loom.py bead new|claim|close|show|list`, never bd itself.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .common import LoomError, read_jsonl

BEAD_IN_BRANCH = re.compile(r"(?P<bead>[a-z][a-z0-9]*-[a-z0-9]{2,}(?:\.[0-9]+)*)")


def _exports(repo: Path, root: Path) -> list[Path]:
    return [root / "work" / "beads.jsonl", repo / "design" / "beads.jsonl"]


def _bd_json(repo: Path, *args: str) -> object | None:
    if not shutil.which("bd"):
        return None
    # --json right after the subcommand: anything after a `--` would be read as an id
    out = subprocess.run(["bd", args[0], "--json", *args[1:]], cwd=repo, capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        return None
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return None


def read_bead(repo: Path, bead: str, root: Path) -> dict:
    """One bead by id, from the active backend, then a committed bd export."""
    if tracker(repo) == "file":
        for item in _store(root):
            if item.get("id") == bead:
                return _as_bead(item)
    data = _bd_json(repo, "show", "--", bead) if tracker(repo) == "bd" else None
    item = data[0] if isinstance(data, list) and data else data
    if isinstance(item, dict) and item.get("id") == bead:
        return item
    for export in _exports(repo, root):
        if export.is_file():
            for line in export.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    if entry.get("id") == bead:
                        return entry
    raise LoomError(f"bead {bead} not found (bd show, {store_path(root).name}, or a committed beads.jsonl)")


def all_beads(repo: Path, root: Path) -> list[dict]:
    """Every bead, open or closed. Used by trace; no network, no model."""
    if tracker(repo) == "bd":
        data = _bd_json(repo, "list", "--all", "--limit", "0")
        if isinstance(data, list):
            return [b for b in data if isinstance(b, dict)]
    found = {item["id"]: _as_bead(item) for item in _store(root)} if tracker(repo) == "file" else {}
    for export in _exports(repo, root):
        if export.is_file():
            for line in export.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    found.setdefault(entry.get("id"), entry)
            break
    return list(found.values())


def acceptance_command(bead: dict) -> str:
    """The command in a bead's acceptance text: the first `backticked` span, else the text."""
    text = (bead.get("acceptance_criteria") or bead.get("acceptance") or "").strip()
    match = re.search(r"`([^`]+)`", text)
    return match.group(1).strip() if match else text


def tracker(repo: Path) -> str:
    """The backend this repo uses: "bd" or "file" (auto resolves by whether bd is on PATH)."""
    from .config import settings

    mode = settings(repo).tracker
    if mode not in ("auto", "bd", "file"):
        raise LoomError(f"tracker must be auto, bd or file, not {mode!r}")
    if mode == "auto":
        return "bd" if shutil.which("bd") else "file"
    return mode


def store_path(root: Path) -> Path:
    return root / "work" / "store.jsonl"


STATUS_RANK = {"closed": 2, "in_progress": 1, "blocked": 1}


def _store_lines(root: Path) -> list[dict]:
    """Every store line as written, duplicates of one id included."""
    return read_jsonl(store_path(root))


def store_items(root: Path) -> list[dict]:
    """Every store line; raises LoomError naming the lines when the store has conflict markers."""
    return _store_lines(root)


def one_per_id(items: list[dict]) -> list[dict]:
    """One entry per bead id, in the order the ids first appear.

    A merge of two branches can keep two lines for one id. The line with the most advanced
    status wins (closed, then in_progress or blocked, then open and anything else); on a tie
    the later line wins. Every reader of the store goes through this, so they all agree.
    """
    chosen: dict[str, dict] = {}
    for item in items:
        old = chosen.get(item["id"])
        if old is None or STATUS_RANK.get(item.get("status", ""), 0) >= STATUS_RANK.get(old.get("status", ""), 0):
            chosen[item["id"]] = item
    return list(chosen.values())


def duplicate_ids(root: Path) -> list[str]:
    """Ids with more than one line in the store file, sorted: what a merge left behind."""
    seen: dict[str, int] = {}
    for item in _store_lines(root):
        seen[item["id"]] = seen.get(item["id"], 0) + 1
    return sorted(bead for bead, count in seen.items() if count > 1)


def _store(root: Path) -> list[dict]:
    """The store resolved to one entry per id (see one_per_id)."""
    return one_per_id(_store_lines(root))


def _save_store(root: Path, items: list[dict]) -> None:
    """Write the store with one line per bead id."""
    path = store_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = (json.dumps(item, ensure_ascii=False) + "\n" for item in one_per_id(items))
    path.write_text("".join(lines), encoding="utf-8")


def _as_bead(item: dict) -> dict:
    """A store entry in the field names bd uses, so every reader sees one shape."""
    return {
        "id": item["id"],
        "title": item.get("title", ""),
        "issue_type": item.get("type", "task"),
        "status": item.get("status", "open"),
        "description": item.get("description", ""),
        "acceptance_criteria": item.get("acceptance", ""),
        "spec_id": item.get("spec_id", ""),
        # store keys added in 0.5.0; older lines read as empty lists
        "dependencies": [{"depends_on_id": d, "type": "blocks"} for d in item.get("deps", [])],
        "notes": list(item.get("notes", [])),
        "labels": list(item.get("labels", [])),
    }


def show_lines(bead: dict) -> list[str]:
    """`loom.py bead show`: one bead in plain lines, the same on bd and the file store."""
    # file store and `bd list` use depends_on_id; `bd show --json` keys the dependency by id
    deps = [d.get("depends_on_id") or d.get("id", "") for d in bead.get("dependencies") or [] if isinstance(d, dict)]
    notes = bead.get("notes") or []
    if isinstance(notes, str):  # bd keeps notes as one text field
        notes = [n for n in notes.splitlines() if n.strip()]
    lines = [
        f"{bead['id']} {bead.get('status', '')} {bead.get('issue_type', '')} {bead.get('spec_id', '') or '-'}",
        f"title: {bead.get('title', '')}",
        f"acceptance: {bead.get('acceptance_criteria') or bead.get('acceptance') or '—'}",
        f"deps: {', '.join(deps) or '—'}",
        f"labels: {', '.join(bead.get('labels') or []) or '—'}",
        "notes:" + ("" if notes else " —"),
        *(f"- {n}" for n in notes),
    ]
    if bead.get("description"):
        lines += ["description:", bead["description"].rstrip()]
    return lines


def main_repo(repo: Path) -> Path:
    """The main checkout of repo: the parent of git's common dir, so a linked worktree named
    agent-abc still names the repo it belongs to. Falls back to repo when git cannot say."""
    out = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=repo, capture_output=True, text=True)
    common = out.stdout.strip()
    if out.returncode != 0 or not common:
        return repo
    path = Path(common)
    return (path if path.is_absolute() else repo / path).resolve().parent


def new_bead(repo: Path, root: Path, fields: dict) -> str:
    """Create a bead in the active backend and return its id."""
    if tracker(repo) == "bd":
        cmd = ["bd", "create", fields["title"], "--silent", "-t", fields.get("type", "task")]
        if fields.get("paths"):  # bd has no paths field; metrics reads paths from the file store only
            described = fields.get("description", "") + f"\npaths: {' '.join(fields['paths'])}"
            fields = {**fields, "description": described.strip()}
        for flag, key in (("--spec-id", "spec_id"), ("--acceptance", "acceptance"), ("--description", "description")):
            if fields.get(key):
                cmd += [flag, fields[key]]
        out = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if out.returncode != 0:
            raise LoomError(f"bd create failed: {out.stderr.strip() or out.stdout.strip()}")
        return out.stdout.strip().splitlines()[-1].strip()
    items = _store(root)
    prefix = re.sub(r"[^a-z0-9]", "", main_repo(repo).name.lower())[:8] or "loom"
    number = 1 + max((int(i["id"].rsplit("-", 1)[1]) for i in items if i["id"].rsplit("-", 1)[-1].isdigit()), default=0)
    bead_id = f"{prefix}-{number}"
    items.append(
        {
            "id": bead_id,
            "title": fields["title"],
            "type": fields.get("type", "task"),
            "status": "open",
            "description": fields.get("description", ""),
            "acceptance": fields.get("acceptance", ""),
            "spec_id": fields.get("spec_id", ""),
            "paths": list(fields.get("paths") or []),
        }
    )
    _save_store(root, items)
    return bead_id


def set_status(repo: Path, root: Path, bead: str, status: str, reason: str = "") -> None:
    if tracker(repo) == "bd":
        cmd = (
            ["bd", "close", bead, "--reason", reason or "closed"]
            if status == "closed"
            else ["bd", "update", bead, "--status", status]
        )
        out = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if out.returncode != 0:
            raise LoomError(f"bd refused {status} for {bead}: {out.stderr.strip() or out.stdout.strip()}")
        return
    items = _store(root)
    for item in items:
        if item["id"] == bead:
            item["status"] = status
            _save_store(root, items)
            return
    raise LoomError(f"{bead} is not in {store_path(root).name}; create it with `loom.py bead new`")


def update_bead(repo: Path, root: Path, bead: str, fields: dict) -> None:
    fields = {k: v for k, v in fields.items() if v is not None}
    if tracker(repo) == "bd":
        cmd = ["bd", "update", bead]
        for key, value in fields.items():
            cmd += [f"--{key.replace('_', '-')}", value]
        out = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if out.returncode != 0:
            raise LoomError(f"bd update failed for {bead}: {out.stderr.strip() or out.stdout.strip()}")
        return
    items = _store(root)
    for item in items:
        if item["id"] == bead:
            item.update(fields)
            _save_store(root, items)
            return
    raise LoomError(f"{bead} is not in {store_path(root).name}")


def _bd_run(repo: Path, what: str, cmd: list[str]) -> None:
    """Run one bd command in the repo; a non-zero exit becomes a LoomError naming `what`."""
    out = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    if out.returncode != 0:
        raise LoomError(f"bd {what} failed: {out.stderr.strip() or out.stdout.strip()}")


def _store_edit(root: Path, bead: str, change) -> None:
    """Apply `change(item)` to one file-store entry and save; LoomError when the id is absent."""
    items = _store(root)
    for item in items:
        if item["id"] == bead:
            change(item)
            _save_store(root, items)
            return
    raise LoomError(f"{bead} is not in {store_path(root).name}; create it with `loom.py bead new`")


def _append_unique(item: dict, key: str, value: str) -> None:
    """Append `value` to the list `item[key]` (missing on older store lines) unless already there."""
    values = item.setdefault(key, [])
    if value not in values:
        values.append(value)


def add_dep(repo: Path, root: Path, later: str, earlier: str) -> None:
    """Record that `later` is blocked by `earlier`: `bd dep add`, or store key `deps`.

    Raises:
        LoomError: a bead depending on itself, bd refusing, or `later` not in the file store.
    """
    if later == earlier:
        raise LoomError(f"{later} cannot depend on itself")
    if tracker(repo) == "bd":
        _bd_run(repo, f"dep add {later} {earlier}", ["bd", "dep", "add", later, earlier])
        return
    _store_edit(root, later, lambda item: _append_unique(item, "deps", earlier))


def add_note(repo: Path, root: Path, bead: str, text: str) -> None:
    """Append one note line to a bead: store key `notes`, or bd's notes text field.

    Raises:
        LoomError: bd show unreadable or bd refusing, or the bead not in the file store.
    """
    if tracker(repo) == "bd":
        # `bd update --notes` replaces the whole field; read it and write it back with the line appended
        data = _bd_json(repo, "show", "--", bead)
        item = data[0] if isinstance(data, list) and data else data
        if not isinstance(item, dict) or item.get("id") != bead:
            raise LoomError(f"bd show {bead} gave no bead; not writing notes that would drop the old ones")
        old = (item.get("notes") or "").rstrip("\n")
        _bd_run(repo, f"update {bead} --notes", ["bd", "update", bead, "--notes", f"{old}\n{text}" if old else text])
        return
    _store_edit(root, bead, lambda item: item.setdefault("notes", []).append(text))


def mark_owner(repo: Path, root: Path, bead: str) -> None:
    """Label a bead `owner` and set it blocked, so `bead list --label owner` finds it.

    Raises:
        LoomError: bd refusing, or the bead not in the file store.
    """
    if tracker(repo) == "bd":
        _bd_run(repo, f"update {bead}", ["bd", "update", bead, "--add-label", "owner", "--status", "blocked"])
        return

    def change(item: dict) -> None:
        _append_unique(item, "labels", "owner")
        item["status"] = "blocked"

    _store_edit(root, bead, change)


def _predecessors(repo: Path, root: Path, beads: list[dict]) -> dict[str, set[str]]:
    """For each bead id, the bead ids that must be listed before it.

    A bead's decisions are the D ids in its spec_id REQs' `source:`. It waits for every bead
    that is not closed and owns a decision among the transitive `parents:` of its own. A bead
    with no D link waits for its `dependencies` (blocked-by) instead.
    """
    from .trace import build, ids_in  # trace imports this module

    g = build(repo, root)
    ids = {b["id"] for b in beads}

    def own(bead: dict) -> set[str]:
        reqs = ids_in(bead.get("spec_id", ""))
        return {d for r in reqs for d in ids_in(g.reqs.get(r, {}).get("source", "")) if d in g.decisions}

    def ancestors(decisions: set[str]) -> set[str]:
        seen: set[str] = set()
        todo = [p for d in decisions for p in ids_in(g.decisions[d].get("parents", ""))]
        while todo:
            d = todo.pop()
            if d in g.decisions and d not in seen:
                seen.add(d)
                todo.extend(ids_in(g.decisions[d].get("parents", "")))
        return seen

    decisions = {b["id"]: own(b) for b in beads}
    open_owners: dict[str, set[str]] = {}
    for bead in beads:
        if bead.get("status") != "closed":
            for d in decisions[bead["id"]]:
                open_owners.setdefault(d, set()).add(bead["id"])
    before: dict[str, set[str]] = {}
    for bead in beads:
        bid = bead["id"]
        if decisions[bid]:
            wait = {o for d in ancestors(decisions[bid]) for o in open_owners.get(d, ())}
        else:
            deps = [
                d.get("depends_on_id") or d.get("id") for d in bead.get("dependencies") or [] if isinstance(d, dict)
            ]
            wait = {d for d in deps if d in ids}
        before[bid] = wait - {bid}
    return before


def _find_cycle(before: dict[str, set[str]]) -> list[str] | None:
    """One cycle in the wait graph as a closed id path, or None."""
    state: dict[str, int] = {}
    for start in sorted(before):
        if state.get(start):
            continue
        path: list[str] = []
        stack = [(start, iter(sorted(before[start])))]
        state[start] = 1
        path.append(start)
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                stack.pop()
                path.pop()
                state[node] = 2
            elif state.get(nxt) == 1:
                return path[path.index(nxt) :] + [nxt]
            elif not state.get(nxt):
                state[nxt] = 1
                path.append(nxt)
                stack.append((nxt, iter(sorted(before[nxt]))))
    return None


def dgraph_order(repo: Path, root: Path, beads: list[dict]) -> list[dict]:
    """Beads in D-graph order: layer = 1 + the deepest bead it waits for, then bead id.

    A cycle is reported on stderr and the beads come back in id order.
    """
    beads = [b for b in beads if b.get("id")]
    by_id = sorted(beads, key=lambda b: b["id"])
    before = _predecessors(repo, root, beads)
    cycle = _find_cycle(before)
    if cycle:
        print(f"loom: D-graph cycle {' -> '.join(cycle)}; listing by id", file=sys.stderr)
        return by_id
    layer: dict[str, int] = {}

    def depth(bid: str) -> int:
        if bid not in layer:
            layer[bid] = 1 + max((depth(p) for p in before[bid]), default=-1)
        return layer[bid]

    return sorted(by_id, key=lambda b: (depth(b["id"]), b["id"]))


def cmd_bead(args, repo: Path, root: Path) -> int:
    """loom.py bead new|claim|close|show|update|dep|note|list: the same commands on bd and on the file store."""
    if args.action == "new":
        if not args.paths:
            print(
                "loom: a bead needs the folders it may change, so close can flag off-scope work.\n"
                f"  fix: loom.py bead new --title {args.title!r} ... --paths <prefix> [<prefix> ...]",
                file=sys.stderr,
            )
            return 2
        fields = {
            "title": args.title,
            "type": args.type,
            "spec_id": args.spec_id or "",
            "acceptance": args.acceptance or "",
            "description": args.description or "",
            "paths": args.paths,
        }
        print(new_bead(repo, root, fields))
        return 0
    if args.action == "claim":
        from .claims import cmd_claim

        args.bead, args.run, args.neighbour, args.predict = args.id, None, None, None
        args.expect_pass, args.spike, args.beads, args.no_bd = False, False, None, False
        return cmd_claim(args, repo, root)
    if args.action == "close":
        set_status(repo, root, args.id, "closed", args.reason or "")
        print(f"closed {args.id} in {tracker(repo)}")
        return 0
    if args.action == "show":
        print("\n".join(show_lines(read_bead(repo, args.id, root))))
        return 0
    if args.action == "update":
        update_bead(repo, root, args.id, {"acceptance": args.acceptance, "spec_id": args.spec_id, "paths": args.paths})
        print(f"updated {args.id} in {tracker(repo)}")
        return 0
    if args.action == "dep":
        add_dep(repo, root, args.later, args.earlier)
        print(f"{args.later} is blocked by {args.earlier} in {tracker(repo)}")
        return 0
    if args.action == "note":
        add_note(repo, root, args.id, args.text)
        print(f"noted on {args.id} in {tracker(repo)}")
        return 0
    beads = all_beads(repo, root)
    if getattr(args, "order", None) == "dgraph":
        beads = dgraph_order(repo, root, beads)
    for bead in beads:
        if args.status and bead.get("status") != args.status:
            continue
        if args.label and args.label not in (bead.get("labels") or []):
            continue
        print(
            f"{bead['id']:<14} {bead.get('status', ''):<12} {bead.get('issue_type', ''):<8} "
            f"{bead.get('spec_id', '') or '-':<14} {bead.get('title', '')}"
        )
    return 0


def claim_in_bd(repo: Path, bead: str) -> str:
    """`bd update <id> --claim` when the tracker is bd; returns a one-line note either way."""
    if tracker(repo) == "file":
        from .config import loom_root

        root = loom_root(repo, None)
        if any(i["id"] == bead for i in _store(root)):
            set_status(repo, root, bead, "in_progress")
            return f"claimed {bead} in {store_path(root).relative_to(repo)}"
        return "tracker file: claim recorded in loom only"
    if not shutil.which("bd"):
        return "bd not on PATH: claim recorded in loom only"
    out = subprocess.run(["bd", "update", bead, "--claim"], cwd=repo, capture_output=True, text=True)
    if out.returncode != 0:
        raise LoomError(f"bd refused the claim for {bead}: {out.stderr.strip() or out.stdout.strip()}")
    return f"bd claim ok for {bead}"


def bead_from_branch(repo: Path, root: Path, branch: str) -> str | None:
    """The first id-shaped part of the branch name that resolves to a real bead.

    A store with conflict markers raises here: the lookup below treats any LoomError as
    "not this candidate", and a conflicted store must not read as "no known bead".
    """
    store_items(root)
    for match in re.finditer(r"(?<![a-z0-9])(?=" + BEAD_IN_BRANCH.pattern + ")", branch):
        found = BEAD_IN_BRANCH.match(branch, match.start())
        if found is None:
            continue
        candidate = found.group("bead")
        for end in range(len(candidate), 0, -1):  # "tally-1-fix" -> try "tally-1-fix", "tally-1", ...
            if candidate[end - 1] in "-.":
                continue
            try:
                read_bead(repo, candidate[:end], root)
                return candidate[:end]
            except LoomError:
                continue
    return None
