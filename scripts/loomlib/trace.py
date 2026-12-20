"""POC — not production code, may be deleted.

The chain graph: Brief SC/Q -> REQ `source` -> D `answers` / `parents` -> bead `spec_id`
-> evidence `bead` -> PM `beads` / `decision at fault`. Reads only field lines
(references/formats.md), beads and evidence records. No model, no network.

Loose ends (each one names the record and the one thing missing):
  sc-without-req        Brief SC that no REQ names in its `source:`
  req-without-bead      REQ with no bead whose spec_id is the REQ, and not deferred
  decision-uncited      D that no REQ source, D parents, bead or PM points to
  question-unanswered   Q in the Brief that no D `answers`
  bead-without-req      bead of a watched type (bead_types) whose spec_id names no REQ
  evidence-not-passing  record without a passing after state
  pm-without-change     post-mortem whose `change` is empty
  friction-without-bead F-entry in <root>/reports/dogfood.md whose `bead:` names no bead
  dangling              a link to an id that does not exist
  duplicate-bead-id     bead id with more than one line in the file store (a merge kept both)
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


@dataclass
class Graph:
    sc: list[str] = field(default_factory=list)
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


def parse_brief(path: Path) -> tuple[list[str], dict[str, str]]:
    sc, questions = [], {}
    if not path.is_file():
        return sc, questions
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^- (SC-\d+|Q-\d+):\s*(.*)$", line)
        if match:
            if match.group(1).startswith("SC-"):
                sc.append(match.group(1))
            else:
                questions[match.group(1)] = match.group(2).strip()
    return sc, questions


def area_of(req_id: str) -> str:
    return req_id.split("-")[1] if req_id.count("-") >= 2 else "-"


def build(repo: Path, root: Path) -> Graph:
    g = Graph()
    g.sc, g.questions = parse_brief(root / "BRIEF.md")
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


def loose_ends(g: Graph, bead_types: tuple[str, ...]) -> list[dict]:
    loose: list[dict] = []
    known = set(g.sc) | set(g.questions) | set(g.reqs) | set(g.decisions) | set(g.pms)

    def add(kind: str, record: str, detail: str) -> None:
        loose.append({"kind": kind, "id": record, "detail": detail})

    cited_sc = {s for req in g.reqs.values() for s in ids_in(req.get("source", "")) if s.startswith("SC-")}
    for sc in g.sc:
        if sc not in cited_sc:
            add("sc-without-req", sc, "no requirement names this success criterion in `source:`")

    for req_id, req in g.reqs.items():
        if not beads_for(g, req_id) and not _deferred(req):
            add("req-without-bead", req_id, "no bead has this REQ as spec_id; create one or mark it deferred")
        for ref in ids_in(req.get("source", "")) + ids_in(req.get("depends-on", "")):
            if ref not in known:
                add("dangling", req_id, f"points to {ref}, which does not exist")

    for d_id, dec in g.decisions.items():
        if dec.get("review status") == "open":
            add(
                "decision-review-open",
                d_id,
                f"decision changed after confirmation; owner runs decision-confirm {d_id} --by <name>",
            )

    for d_id, dec in g.decisions.items():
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
    for d_id, dec in g.decisions.items():
        if d_id not in cited:
            add("decision-uncited", d_id, "no REQ, decision, bead or post-mortem cites it")
        for ref in ids_in(dec.get("answers", "")) + ids_in(dec.get("parents", "")):
            if ref not in known:
                add("dangling", d_id, f"points to {ref}, which does not exist")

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
        if not after_passes(record):
            state = "parked" if "park" in record else ("open" if "after" not in record else "after failed")
            add("evidence-not-passing", bead_id, f"record is {state}")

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
                "evidence": {
                    b: (
                        "pass"
                        if after_passes(g.evidence.get(b))
                        else "missing"
                        if b not in g.evidence
                        else "parked"
                        if "park" in g.evidence[b]
                        else "open"
                        if "after" not in g.evidence[b]
                        else "fail"
                    )
                    for b in beads
                },
                "pms": sorted(
                    p for p, pm in g.pms.items() if set(beads) & set(re.split(r"[,\s]+", pm.get("beads", "")))
                ),
                "deferred": _deferred(req),
                "loose": [end["kind"] for end in g.loose if end["id"] == req_id],
            }
        )
    return rows


def as_dict(g: Graph) -> dict:
    return {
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
        from .flow import flow_data
        from .report import write_trace_html

        html_path = write_trace_html(repo, root, dict(data, flow=flow_data(g)))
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
