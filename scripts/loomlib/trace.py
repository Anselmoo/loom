"""POC — not production code, may be deleted.

The chain graph: Brief SC/Q -> REQ `source` -> D `answers` / `parents` -> bead `spec_id`
-> evidence `bead` -> PM `beads` / `decision at fault`. Reads only field lines
(references/formats.md), beads and evidence records. No model, no network.

Loose ends (each one names the record and the one thing missing):
  sc-without-req        Brief SC that no REQ names in its `source:`
  req-without-bead      REQ with no bead whose spec_id is the REQ, and not deferred
  decision-uncited      D that no REQ source, D parents, bead or PM points to
  decision-superseded   REQ whose source names a replaced D, or a replaced D that leads to no D in force
  question-unanswered   Q in the Brief that no D `answers`
  bead-without-req      bead of a watched type (bead_types) whose spec_id names no REQ
  evidence-not-passing  record without a passing after state
  pm-without-change     post-mortem whose `change` is empty
  friction-without-bead F-entry in <root>/reports/dogfood.md whose `bead:` names no bead
  dangling              a link to an id that does not exist
  duplicate-bead-id     bead id with more than one line in the file store (a merge kept both)

A dangling entry also carries `target`, the id that does not exist, and an evidence-not-passing
entry carries `state` (failed, open or parked), so a page can group and weigh them without
reading the English detail. Every requirement gets one state from `req_state`, used by every
view of TRACE.html: broken, deferred, done, in progress ("progress") or waiting.
"""

from __future__ import annotations

import argparse
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .beads import all_beads, duplicate_ids
from .config import settings
from .evidence import after_passes
from .pm import parse_pm
from .review import basis, research_gap, research_paths, review_open
from .review import blocks as decision_blocks

ID = re.compile(r"\b(SC-\d+|Q-\d+|REQ-[A-Z0-9]+-\d+|D-\d+|PM-\d+|F-\d+)\b")
FIELD = re.compile(r"^- ([a-z][a-z -]*):\s*(.*)$")
HEADER = re.compile(r"^#{2,3} (REQ-[A-Z0-9]+-\d+|D-\d+|F-\d+)\b\s*(?:—|-)?\s*(.*)$")
STATES = ("done", "progress", "waiting", "deferred", "broken")


@dataclass
class Graph:
    sc: list[str] = field(default_factory=list)
    goals: dict[str, str] = field(default_factory=dict)
    questions: dict[str, str] = field(default_factory=dict)
    reqs: dict[str, dict] = field(default_factory=dict)
    decisions: dict[str, dict] = field(default_factory=dict)
    beads: dict[str, dict] = field(default_factory=dict)
    evidence: dict[str, dict] = field(default_factory=dict)
    pms: dict[str, dict] = field(default_factory=dict)
    friction: dict[str, dict] = field(default_factory=dict)
    duplicates: list[str] = field(default_factory=list)
    loose: list[dict] = field(default_factory=list)


PINNED = re.compile(r"\bsha256:[0-9a-f]{64}\b")


def ids_in(text: str) -> list[str]:
    return ID.findall(text or "")


def parse_blocks(path: Path) -> dict[str, dict]:
    """`### REQ-..` / `## D-..` headers, each followed by `- key: value` lines."""
    blocks: dict[str, dict] = {}
    current: dict | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        header = HEADER.match(line)
        if header:
            current = {"id": header.group(1), "title": header.group(2).strip(), "file": path.name}
            blocks[header.group(1)] = current
            continue
        match = FIELD.match(line)
        if match and current is not None:
            current[match.group(1).strip()] = match.group(2).strip()
    return blocks


def parse_brief(path: Path) -> tuple[list[str], dict[str, str], dict[str, str]]:
    """The Brief's success criteria in order, its questions and the plain text of each criterion.

    Args:
        path (Path): the Brief, `<root>/BRIEF.md`; a missing file gives three empty results.

    Returns:
        tuple[list[str], dict[str, str], dict[str, str]]: SC ids, Q id -> text, and SC id -> its
        text before the first " — " (the "tested by" clause is left out).
    """
    sc, questions, goals = [], {}, {}
    if not path.is_file():
        return sc, questions, goals
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^- (SC-\d+|Q-\d+):\s*(.*)$", line)
        if match:
            if match.group(1).startswith("SC-"):
                sc.append(match.group(1))
                goals[match.group(1)] = match.group(2).split(" — ")[0].strip()
            else:
                questions[match.group(1)] = match.group(2).strip()
    return sc, questions, goals


def area_of(req_id: str) -> str:
    return req_id.split("-")[1] if req_id.count("-") >= 2 else "-"


def build(repo: Path, root: Path) -> Graph:
    g = Graph()
    g.sc, g.questions, g.goals = parse_brief(root / "BRIEF.md")
    for path in sorted((root / "requirements").glob("*.md")):
        g.reqs.update({k: v for k, v in parse_blocks(path).items() if k.startswith("REQ-")})
    for path in sorted((root / "decisions").glob("*.md")):
        entries = {k: v for k, v in parse_blocks(path).items() if k.startswith("D-")}
        from .chain import confirmed

        raw = decision_blocks(path.read_text(encoding="utf-8"))
        for key, entry in entries.items():
            if confirmed(entry, settings(repo).owner) and key in raw and review_open(repo, root, path, key, raw[key]):
                entry["review status"] = "open"
            missing = [rel for rel in research_paths(raw.get(key, "")) if basis(root, rel) is None]
            if missing:
                entry["research status"] = "missing"
                entry["research"] = ", ".join(missing)
            elif key in raw and (gap := research_gap(root, raw[key], entry.get("door", ""))):
                entry["research status"] = "unmeasured"
                entry["research gap"] = gap
        g.decisions.update(entries)
    for bead in all_beads(repo, root):
        if bead.get("id") and bead.get("issue_type") != "epic":
            g.beads[bead["id"]] = bead
    g.duplicates = duplicate_ids(root)
    for path in sorted((root / "evidence").glob("*/record.toml")):
        try:
            record = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError:
            continue
        g.evidence[record.get("bead", path.parent.name)] = record
    for path in sorted((root / "postmortems").glob("PM-*.md")):
        g.pms[path.stem] = parse_pm(path)
    friction_log = root / "reports" / "dogfood.md"  # the friction log is a record type
    if friction_log.is_file():
        g.friction = {k: v for k, v in parse_blocks(friction_log).items() if k.startswith("F-")}
    g.loose = loose_ends(g, settings(repo).bead_types)
    return g


def _deferred(req: dict) -> bool:
    return "deferred" in (req.get("release", "") + " " + req.get("status", "")).lower()


def beads_for(g: Graph, req_id: str) -> list[str]:
    return sorted(b for b, bead in g.beads.items() if req_id in ids_in(bead.get("spec_id", "")))


def decisions_for(g: Graph, req_id: str) -> list[str]:
    cited = set(ids_in(g.reqs.get(req_id, {}).get("source", "")))
    answering = {d for d, dec in g.decisions.items() if req_id in ids_in(dec.get("answers", ""))}
    return sorted((cited | answering) & set(g.decisions))


def superseded(dec: dict) -> bool:
    """A D-entry whose `superseded by:` holds more than a dash is no longer in force."""
    return dec.get("superseded by", "").strip() not in ("", "—", "-")


def in_force(g: Graph, d_id: str) -> list[str]:
    """The decisions that stand for `d_id` today: itself, or the ends of its `superseded by:` chain.

    Returns:
        list[str]: ids in first-seen order. An id that no file defines is kept, so the caller can
        name it. Empty when the chain runs in a circle or a `superseded by:` names no D id.
    """
    ends: list[str] = []
    seen: set[str] = set()
    todo = [d_id]
    while todo:
        current = todo.pop(0)
        if current in seen:
            continue
        seen.add(current)
        dec = g.decisions.get(current, {})
        if superseded(dec):
            todo += [ref for ref in ids_in(dec["superseded by"]) if ref.startswith("D-")]
        else:
            ends.append(current)
    return ends


def known_ids(g: Graph) -> set[str]:
    """Every id a link may point to: success criteria, questions, requirements, decisions, post-mortems."""
    return set(g.sc) | set(g.questions) | set(g.reqs) | set(g.decisions) | set(g.pms)


def links_of(g: Graph, record: str) -> list[str]:
    """The ids a requirement (`source`, `depends-on`) or a decision (`answers`, `parents`, `superseded by`) names."""
    if record in g.reqs:
        block, names = g.reqs[record], ("source", "depends-on")
    else:
        block, names = g.decisions.get(record, {}), ("answers", "parents", "superseded by")
    return [ref for name in names for ref in ids_in(block.get(name, ""))]


def missing_refs(g: Graph, record: str, known: set[str] | None = None) -> list[str]:
    """The ids a requirement or decision points to that no record defines.

    Args:
        g (Graph): the chain graph.
        record (str): a REQ or D id.
        known (set[str] | None): `known_ids(g)`, passed in when called once per record.

    Returns:
        list[str]: the missing ids once each, in first-seen order; empty when every link resolves.
    """
    known = known_ids(g) if known is None else known
    return list(dict.fromkeys(ref for ref in links_of(g, record) if ref not in known))


def evidence_state(record: dict | None) -> str:
    """One word for an evidence record: pass, fail (the after state fails), parked, open (no after) or missing."""
    if record is None:
        return "missing"
    if after_passes(record):
        return "pass"
    if "park" in record:
        return "parked"
    return "open" if "after" not in record else "fail"


def req_state(g: Graph, req_id: str, known: set[str] | None = None) -> str:
    """The one state of a requirement that every view of TRACE.html shows.

    Precedence: broken (a link to a missing id, or a work package whose evidence fails), then
    deferred (`release` or `status` says deferred), then done (work packages, all passing), then
    progress (work packages, not all passing), then waiting (no work package).

    Args:
        g (Graph): the chain graph.
        req_id (str): the requirement.
        known (set[str] | None): `known_ids(g)`, passed in when called once per requirement.

    Returns:
        str: one of STATES.
    """
    beads = beads_for(g, req_id)
    evidence = [evidence_state(g.evidence.get(b)) for b in beads]
    if missing_refs(g, req_id, known) or "fail" in evidence:
        return "broken"
    if _deferred(g.reqs[req_id]):
        return "deferred"
    if beads:
        return "done" if all(e == "pass" for e in evidence) else "progress"
    return "waiting"


def states(g: Graph) -> dict[str, str]:
    """`req_state` for every requirement."""
    known = known_ids(g)
    return {req_id: req_state(g, req_id, known) for req_id in g.reqs}


def kind_of(ident: str) -> int:
    """The lineage column of an id: 0 goals and questions, 1 decisions, 2 requirements, 3 work packages.

    A missing PM or F id is an origin a requirement names in `source:`, so it sits in column 0.
    Any id that is not an SC, Q, D, REQ, PM or F id is a work package.
    """
    if ident.startswith("D-"):
        return 1
    if ident.startswith("REQ-"):
        return 2
    return 0 if re.match(r"(SC|Q|PM|F)-\d+$", ident) else 3


def natural(ident: str) -> list:
    """Sort key that orders the numbers inside an id by value: tally-2 before tally-10."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", ident)]


def missing_targets(g: Graph) -> list[dict]:
    """Dangling loose ends grouped by the id they miss, the most referenced first.

    Returns:
        list[dict]: per missing id `id`, `type` (question, decision, requirement, success
        criterion or record) and `refs`, the referring records once each: requirements first,
        then decisions, each in natural id order.
    """
    groups: dict[str, list[str]] = {}
    for end in g.loose:
        if end["kind"] == "dangling":
            refs = groups.setdefault(end["target"], [])
            if end["id"] not in refs:
                refs.append(end["id"])
    types = {"Q": "question", "D": "decision", "REQ": "requirement", "SC": "success criterion"}
    out = [
        {
            "id": target,
            "type": types.get(target.split("-")[0], "record"),
            "refs": sorted(refs, key=lambda r: (-kind_of(r), natural(r))),
        }
        for target, refs in groups.items()
    ]
    return sorted(out, key=lambda t: (-len(t["refs"]), natural(t["id"])))


def loose_ends(g: Graph, bead_types: tuple[str, ...]) -> list[dict]:
    loose: list[dict] = []
    known = known_ids(g)

    def add(kind: str, record: str, detail: str, **extra: str) -> None:
        loose.append({"kind": kind, "id": record, "detail": detail, **extra})

    cited_sc = {s for req in g.reqs.values() for s in ids_in(req.get("source", "")) if s.startswith("SC-")}
    for sc in g.sc:
        if sc not in cited_sc:
            add("sc-without-req", sc, "no requirement names this success criterion in `source:`")

    for req_id, req in g.reqs.items():
        if not beads_for(g, req_id) and not _deferred(req):
            add("req-without-bead", req_id, "no bead has this REQ as spec_id; create one or mark it deferred")
        for ref in ids_in(req.get("source", "")) + ids_in(req.get("depends-on", "")):
            if ref not in known:
                add("dangling", req_id, f"points to {ref}, which does not exist", target=ref)

    for req_id, req in g.reqs.items():
        for ref in dict.fromkeys(ids_in(req.get("source", ""))):
            ends = in_force(g, ref) if superseded(g.decisions.get(ref, {})) else []
            if ends and not _deferred(req):
                new = ", ".join(ends)
                add("decision-superseded", req_id, f"`source:` names {ref}, superseded by {new}; cite {new} instead")
    for d_id, dec in g.decisions.items():
        if superseded(dec) and not in_force(g, d_id):
            add("decision-superseded", d_id, "`superseded by:` names no decision in force; name the D that replaces it")

    standing = {d_id: dec for d_id, dec in g.decisions.items() if not superseded(dec)}  # a replaced D blocks nothing
    for d_id, dec in standing.items():
        if dec.get("review status") == "open":
            add(
                "decision-review-open",
                d_id,
                f"decision changed after confirmation; owner runs decision-confirm {d_id} --by <name>",
            )

    for d_id, dec in standing.items():
        if dec.get("research status") == "missing":
            add("research-missing", d_id, f"{dec['research']} is missing or has no `## Basis` section")
        if dec.get("research status") == "unmeasured":
            add("research-unmeasured", d_id, f"{dec['research gap']}; the question stays open")
        if dec.get("data") and not PINNED.search(dec["data"]):
            add("data-unpinned", d_id, "`data:` names no `sha256:<64 hex>`, so the data cannot be checked")

    cited: set[str] = set()
    for req in g.reqs.values():
        cited.update(ids_in(req.get("source", "")))
    for dec in g.decisions.values():
        cited.update(ids_in(dec.get("parents", "")))
    for bead in g.beads.values():
        cited.update(ids_in(" ".join(str(bead.get(k, "")) for k in ("spec_id", "description", "notes"))))
    for pm in g.pms.values():
        cited.update(ids_in(pm.get("decision at fault", "")))
    for d_id in g.decisions:
        if d_id not in cited and d_id in standing:
            add("decision-uncited", d_id, "no REQ, decision, bead or post-mortem cites it")
        for ref in links_of(g, d_id):
            if ref not in known:
                add("dangling", d_id, f"points to {ref}, which does not exist", target=ref)

    answered: set[str] = set()
    for dec in g.decisions.values():
        answered.update(ids_in(dec.get("answers", "")))
    for q_id in g.questions:
        if q_id not in answered:
            add("question-unanswered", q_id, "no decision answers it")

    for bead_id, bead in sorted(g.beads.items()):
        if bead.get("issue_type") in bead_types and not any(r in g.reqs for r in ids_in(bead.get("spec_id", ""))):
            add("bead-without-req", bead_id, "spec_id names no REQ: `bd update <id> --spec-id REQ-..`")

    for bead_id, bead in sorted(g.beads.items()):  # bd order follows REQ depends-on
        if bead.get("status") == "closed":
            continue
        blocked_by = {d.get("depends_on_id") for d in bead.get("dependencies") or [] if isinstance(d, dict)}
        for req_id in ids_in(bead.get("spec_id", "")):
            for needed in ids_in(g.reqs.get(req_id, {}).get("depends-on", "")):
                earlier = set(beads_for(g, needed)) - {bead_id}
                if earlier and not earlier & blocked_by:
                    add(
                        "bead-order-vs-depends-on",
                        bead_id,
                        f"{req_id} depends on {needed}; `bd dep add {bead_id} {sorted(earlier)[0]}`",
                    )

    for bead_id, record in sorted(g.evidence.items()):
        ev = evidence_state(record)
        if ev != "pass":
            said = "after failed" if ev == "fail" else ev
            add("evidence-not-passing", bead_id, f"record is {said}", state="failed" if ev == "fail" else ev)

    for f_id, entry in sorted(g.friction.items()):
        if not any(token in g.beads for token in re.findall(r"[a-z][a-z0-9]*-[a-z0-9.]+", entry.get("bead", ""))):
            add("friction-without-bead", f_id, "no bead takes this friction up: file one and name it in `- bead:`")

    for bead_id in g.duplicates:
        add("duplicate-bead-id", bead_id, "the store has more than one line for this id; keep one")

    for pm_id, pm in sorted(g.pms.items()):
        if not pm.get("change"):
            add("pm-without-change", pm_id, "`change` is empty: name the gate, test or STANDARD line")
    return loose


def matrix(g: Graph) -> list[dict]:
    rows = []
    known = known_ids(g)
    for req_id, req in sorted(g.reqs.items()):
        beads = beads_for(g, req_id)
        rows.append(
            {
                "req": req_id,
                "area": area_of(req_id),
                "title": req.get("title", ""),
                "source": list(dict.fromkeys(ids_in(req.get("source", "")))),  # one chip per id, first-seen order
                "decisions": decisions_for(g, req_id),
                "beads": beads,
                "evidence": {b: evidence_state(g.evidence.get(b)) for b in beads},
                "pms": sorted(
                    p for p, pm in g.pms.items() if set(beads) & set(re.split(r"[,\s]+", pm.get("beads", "")))
                ),
                "deferred": _deferred(req),
                "loose": [end["kind"] for end in g.loose if end["id"] == req_id],
                "state": req_state(g, req_id, known),
                "missing": missing_refs(g, req_id, known),
            }
        )
    return rows


def state_counts(g: Graph) -> dict[str, int]:
    """How many requirements are in each state; every state is a key, zero included."""
    counts: dict[str, int] = dict.fromkeys(STATES, 0)
    for state in states(g).values():
        counts[state] += 1
    return counts


def as_dict(g: Graph) -> dict:
    return {
        "states": state_counts(g),
        "counts": {
            "success_criteria": len(g.sc),
            "questions": len(g.questions),
            "requirements": len(g.reqs),
            "decisions": len(g.decisions),
            "beads": len(g.beads),
            "evidence": len(g.evidence),
            "postmortems": len(g.pms),
        },
        "matrix": matrix(g),
        "loose_ends": g.loose,
        "friction": [
            {"id": f_id, "date": e.get("title", ""), **{k: e.get(k, "") for k in ("step", "observed", "fix", "bead")}}
            for f_id, e in sorted(g.friction.items())
        ],
    }


def in_progress(repo: Path, root: Path, g: Graph) -> set[str]:
    """Beads whose record is still being worked on: claimed on this branch, or parked."""
    from .claims import current_claim  # claims imports evidence; keep trace importable alone

    claim = current_claim(repo, root) or {}
    busy = {str(b) for b in claim.get("beads") or [claim.get("bead")] if b}
    return busy | {bead for bead, record in g.evidence.items() if "park" in record}


def cmd_trace(args: argparse.Namespace, repo: Path, root: Path) -> int:
    from .coordination import binding

    binding(repo, root)
    g = build(repo, root)
    if getattr(args, "ignore_in_progress", False):
        skip = in_progress(repo, root, g)
        g.loose = [e for e in g.loose if not (e["kind"] == "evidence-not-passing" and e["id"] in skip)]
    data = as_dict(g)
    html_path = None
    if args.html:
        from .common import now
        from .report import trace_flow, write_trace_html

        html_path = write_trace_html(repo, root, dict(data, flow=trace_flow(g, now())))
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif not args.html:
        c = data["counts"]
        print(
            f"trace: {c['requirements']} REQ, {c['questions']} Q, {c['decisions']} D, "
            f"{c['beads']} beads, {c['evidence']} records, {c['postmortems']} PM"
        )
        for row in data["matrix"]:
            print(
                f"  {row['req']:<14} D {','.join(row['decisions']) or '-':<12} "
                f"beads {','.join(row['beads']) or ('deferred' if row['deferred'] else '-')}"
            )
        for end in g.loose:
            print(f"LOOSE {end['kind']}: {end['id']}: {end['detail']}")
        if not g.loose:
            print("no loose ends")
    if html_path is not None:
        print(f"open: {html_path.relative_to(repo).as_posix()}")
    return 1 if (args.strict and g.loose) else 0
