"""The claim gate: a bead is claimed only on a complete chain.

Brief -> REQ -> Q -> D -> bead. `gaps()` lists what is missing for one bead, each entry naming
the missing record and the command that fixes it. `loom.py claim` refuses on the first list
that is not empty; trace reports the same records as loose ends later, this stops work earlier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import settings
from .trace import Graph, build, ids_in

NONE_ACCEPTANCE = {"", "none", "n/a"}


@dataclass
class Verdict:
    gaps: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # provisional two-way decisions, printed on claim


def acceptance_is_none(bead: dict) -> bool:
    """an empty acceptance, "none" in any case or "n/a" is no acceptance."""
    text = (bead.get("acceptance_criteria") or bead.get("acceptance") or "").strip().strip("`").strip()
    return text.lower() in NONE_ACCEPTANCE


def req_closure(g: Graph, reqs: list[str]) -> list[str]:
    """The bead's REQs plus every REQ reachable through `depends-on:`."""
    seen: list[str] = []
    todo = list(reqs)
    while todo:
        req = todo.pop(0)
        if req in seen or req not in g.reqs:
            continue
        seen.append(req)
        todo += [r for r in ids_in(g.reqs[req].get("depends-on", "")) if r.startswith("REQ-")]
    return seen


def one_way(dec: dict) -> bool:
    """a door that is not plainly two-way counts as one-way; `two-way (why)` is two-way."""
    return re.match(r"two-way\b", dec.get("door", "").strip().lower()) is None


def confirmed(dec: dict, owner: str = "") -> bool:
    """`mode: confirmed (..)`; without a `mode:` line, also an entry the owner decided
    (`decided by: <owner>..`) or confirmed (`status: .. confirmed by <owner>`)."""
    mode = dec.get("mode", "").strip().lower()
    if mode:
        return mode.startswith("confirmed")
    if not owner:
        return False
    name = re.escape(owner.strip().lower())
    decided = re.match(rf"{name}\b", dec.get("decided by", "").strip().lower())
    status = re.search(rf"\bconfirmed by {name}\b", dec.get("status", "").lower())
    return bool(decided or status)


def check_decision(d_id: str, g: Graph, why: str, verdict: Verdict, owner: str = "") -> None:
    dec = g.decisions.get(d_id)
    if dec is None:
        verdict.gaps.append(f"{d_id} ({why}) does not exist: write it with /loom:loom-decide")
        return
    if confirmed(dec, owner):
        return
    if one_way(dec):
        door = dec.get("door") or "no door, so one-way: an unknown door counts as one-way"
        verdict.gaps.append(
            f"{d_id} ({why}) is {dec.get('mode') or 'without a mode'} but its door is {door}: "
            f"the owner confirms it (`mode: confirmed (<who>)`) in a /loom:loom-decide round"
        )
    else:
        verdict.notes.append(f"{d_id} ({why}) is provisional, two-way: claim allowed")


def gaps(repo: Path, root: Path, bead_id: str, bead: dict, g: Graph | None = None) -> Verdict:
    g = g if g is not None else build(repo, root)
    owner = settings(repo).owner
    verdict = Verdict()
    spec = [r for r in ids_in(bead.get("spec_id", "")) if r.startswith("REQ-")]
    if not spec:
        verdict.gaps.append(f"{bead_id} names no requirement: `bd update {bead_id} --spec-id REQ-..`")
        return verdict
    for req in spec:
        if req not in g.reqs:
            verdict.gaps.append(
                f"{req} (spec_id of {bead_id}) does not exist: write it in {root.name}/requirements/ "
                f"(/loom:loom-decide) or fix the link with `bd update {bead_id} --spec-id REQ-..`"
            )
    for req in req_closure(g, spec):
        source = g.reqs[req].get("source", "").strip()
        refs = ids_in(source)
        if not refs:
            verdict.gaps.append(
                f"{req} has no source: name the SC, Q or D it comes from in its `source:` line "
                f"({g.reqs[req].get('file', 'requirements/')})"
            )
            continue
        for ref in refs:
            if ref.startswith("SC-") and ref not in g.sc:
                verdict.gaps.append(f"{ref} (source of {req}) is not a success criterion in {root.name}/BRIEF.md")
            elif ref.startswith("Q-"):
                answering = sorted(d for d, dec in g.decisions.items() if ref in ids_in(dec.get("answers", "")))
                if not answering and any(r.startswith("D-") for r in refs):
                    continue  # `source: D-008; Q-19`: the D-entry beside it answers it and is checked below
                if not answering:
                    verdict.gaps.append(f"{ref} (source of {req}) has no decision: /loom:loom-decide")
                for d_id in answering:
                    check_decision(d_id, g, f"answers {ref}", verdict, owner)
            elif ref.startswith("D-"):
                check_decision(ref, g, f"source of {req}", verdict, owner)
    return verdict
