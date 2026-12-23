"""`loom.py waiting`: everything that waits for the owner, as direct questions in bundles.

One list instead of one stop per item (#19). The sources:
  review-open          a confirmed D-entry whose text changed after its confirmation
  unconfirmed-one-way  a D-entry with a one-way or unknown door that the owner has not confirmed,
                       `provisional (agent)` answers from an overnight run included
  objection-open       a `- review: <objection> -> open` line of a D-entry
  owner-bead           a bead labelled `owner` that is not closed
  question-one-way     a Brief question no D answers, whose door is one-way or not given

Items that share a D, a Q, a REQ or a bead form one bundle, so related questions are asked
together. A bundle names every bead its answers reach, closed ones too: an answer can reopen
finished work. Inside a bundle a D comes before the D that names it in `parents:`. A bundle
with an item that is a claim-gate gap of the bead claimed on this branch is urgent and comes
first; the decide command may ask it alone, everything else in one round.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .chain import confirmed, one_way
from .config import settings
from .review import blocks as decision_blocks
from .review import question_text
from .trace import Graph, build, ids_in, superseded

# objections first: settling one changes a quoted `review:` line, so the confirmation question comes after
KIND_ORDER = ("question-one-way", "objection-open", "review-open", "unconfirmed-one-way", "agent-answer", "owner-bead")
OPEN_REVIEW = re.compile(r"^- review:\s*(.*?)\s*->\s*open\s*$")
DOOR = re.compile(r"\s*\bdoor:\s*(\S+)")


def _reqs_citing(g: Graph, record: str) -> set[str]:
    return {r for r, req in g.reqs.items() if record in ids_in(req.get("source", ""))}


def _beads_on(g: Graph, reqs: set[str]) -> set[str]:
    return {b for b, bead in g.beads.items() if set(ids_in(bead.get("spec_id", ""))) & reqs}


def _raw_blocks(root: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    for path in sorted((root / "decisions").glob("*.md")):
        found.update(decision_blocks(path.read_text(encoding="utf-8")))
    return found


def _decision_links(g: Graph, d_id: str) -> tuple[set[str], set[str]]:
    """(ids that join bundles, beads the answer reaches) for one D-entry."""
    dec = g.decisions.get(d_id, {})
    questions = set(ids_in(dec.get("answers", "")))
    reqs = _reqs_citing(g, d_id).union(*(_reqs_citing(g, q) for q in questions))
    reqs |= {r for r in questions if r.startswith("REQ-")}
    beads = _beads_on(g, reqs)
    return {d_id, *ids_in(dec.get("parents", "")), *questions, *reqs, *beads}, beads


def items(repo: Path, root: Path, g: Graph) -> list[dict]:
    owner = settings(repo).owner
    raw = _raw_blocks(root)
    found: list[dict] = []

    def add(kind: str, item_id: str, question: str, proposed: str, links: set[str], beads: set[str]) -> None:
        found.append(
            {
                "kind": kind,
                "id": item_id,
                "question": question,
                "proposed": proposed,
                "links": sorted(links),
                "beads": sorted(beads),
            }
        )

    for d_id, dec in sorted(g.decisions.items()):
        if superseded(dec):
            continue  # the owner is asked about the decision in force, not the replaced one
        links, beads = _decision_links(g, d_id)
        block = raw.get(d_id, "")
        if dec.get("review status") == "open":
            add("review-open", d_id, question_text(d_id, block, root), "confirm | change | defer", links, beads)
        elif one_way(dec) and not confirmed(dec, owner):
            add("unconfirmed-one-way", d_id, question_text(d_id, block, root), "confirm | change | defer", links, beads)
        elif dec.get("mode", "").strip().lower().startswith("provisional (agent)"):
            add("agent-answer", d_id, question_text(d_id, block, root), "keep | change", links, beads)
        for line in block.splitlines():
            match = OPEN_REVIEW.match(line)
            if match:
                question = f"Accept the objection on {d_id}: {match.group(1).rstrip('?.')}?"
                add("objection-open", d_id, question, "accepted | rejected", links, beads)

    for bead_id, bead in sorted(g.beads.items()):
        if "owner" not in (bead.get("labels") or []) or bead.get("status") == "closed":
            continue
        record = g.evidence.get(bead_id)
        if record is not None and "park" not in record:
            continue  # resumed: the owner answered, the label lingers until close
        reqs = set(ids_in(bead.get("spec_id", "")))
        beads = _beads_on(g, reqs) | {bead_id}
        parked = (record or {}).get("park", {}).get("reason", "").strip()
        if parked:  # `park --owner <question>`: ask what was parked, not the bead's title
            question = parked if parked.endswith("?") else f"{parked}?"
        else:
            title = bead.get("title", "").strip().rstrip("?.")
            question = f"Unblock {bead_id} as described: {title}?"
        add("owner-bead", bead_id, question, "unblock | change | defer", {bead_id, *reqs, *beads}, beads)

    answered = {q for dec in g.decisions.values() for q in ids_in(dec.get("answers", ""))}
    for q_id, text in g.questions.items():
        door = DOOR.search(text)
        if q_id in answered or (door and door.group(1).lower().startswith("two-way")):
            continue
        asked, _, default = text.partition("— default:")
        asked = DOOR.sub("", asked).strip().rstrip("?.") + "?"
        reqs = _reqs_citing(g, q_id)
        beads = _beads_on(g, reqs)
        add("question-one-way", q_id, asked, default.strip() or "no default proposed yet", {q_id, *reqs, *beads}, beads)
    return found


def _depth(g: Graph, d_id: str) -> int:
    """How many D ancestors an entry has through `parents:`; a cycle stops the walk."""
    seen: set[str] = set()
    todo = list(ids_in(g.decisions.get(d_id, {}).get("parents", "")))
    while todo:
        parent = todo.pop()
        if parent in seen or parent not in g.decisions:
            continue
        seen.add(parent)
        todo += ids_in(g.decisions[parent].get("parents", ""))
    return len(seen)


def _urgent_ids(repo: Path, root: Path, g: Graph) -> set[str]:
    """Ids the bead claimed on this branch waits on: its claim-gate gaps and its blocked-by beads."""
    from .chain import gaps
    from .claims import current_claim

    claim = current_claim(repo, root)
    if not claim or claim.get("bead") not in g.beads:
        return set()
    bead = claim["bead"]
    named = {i for gap in gaps(repo, root, bead, g.beads[bead], g).gaps for i in ids_in(gap)}
    deps = g.beads[bead].get("dependencies") or []
    return named | {d.get("depends_on_id") for d in deps if isinstance(d, dict) and d.get("depends_on_id")}


def bundles(repo: Path, root: Path, g: Graph | None = None) -> list[dict]:
    g = g if g is not None else build(repo, root)
    found = items(repo, root, g)
    groups: list[list[dict]] = []
    for item in found:  # join every group that shares a link with this item
        joined = [grp for grp in groups if any(set(item["links"]) & set(other["links"]) for other in grp)]
        groups = [grp for grp in groups if grp not in joined] + [[x for grp in joined for x in grp] + [item]]
    urgent = _urgent_ids(repo, root, g)
    result = []
    for grp in groups:
        grp.sort(key=lambda i: (_depth(g, i["id"]), KIND_ORDER.index(i["kind"]), i["id"]))
        beads = sorted({b for i in grp for b in i["beads"]})
        is_urgent = any(i["id"] in urgent and i["kind"] != "objection-open" for i in grp)
        result.append(
            {
                "urgent": is_urgent,
                "items": [{k: v for k, v in i.items() if k != "links"} for i in grp],
                "beads": [{"id": b, "status": g.beads[b].get("status", "open") or "open"} for b in beads],
            }
        )
    return sorted(result, key=lambda b: (not b["urgent"], b["items"][0]["id"]))


def count_line(data: list[dict]) -> str:
    total = sum(len(b["items"]) for b in data)
    return f"waiting for the owner: {total} item(s) in {len(data)} bundle(s)"


def text_lines(data: list[dict]) -> list[str]:
    lines = [count_line(data)]
    for number, bundle in enumerate(data, start=1):
        beads = ", ".join(f"{b['id']} (closed)" if b["status"] == "closed" else b["id"] for b in bundle["beads"])
        lines.append(f"bundle {number}{' (urgent)' if bundle['urgent'] else ''}: beads {beads or '—'}")
        for item in bundle["items"]:
            first, *rest = item["question"].splitlines()
            lines.append(f"  {item['id']} [{item['kind']}] {first}  proposed: {item['proposed']}")
            lines += [f"    {line}" for line in rest]
    return lines


def cmd_waiting(args: argparse.Namespace, repo: Path, root: Path) -> int:
    data = bundles(repo, root)
    if args.json:
        print(json.dumps({"count": sum(len(b["items"]) for b in data), "bundles": data}, indent=2))
    else:
        print("\n".join(text_lines(data)))
    return 0
