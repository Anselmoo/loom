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
from .review import one_way_door
from .trace import Graph, build, ids_in, in_force, superseded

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


# a word ends at the end of the text, a space, `,`, `;` or `(`: `Ada` is not `Ada-Lovelace` or `Ada.Smith`
WORD_END = r"(?=$|[\s,;(])"


def one_way(dec: dict) -> bool:
    """only `two-way` or `two-way (why)` is two-way; any other door, `two-way, unless ..` too, is one-way."""
    return one_way_door(dec.get("door", ""))


def confirmed(dec: dict, owner: str = "") -> bool:
    """`mode: confirmed (..)`; without a `mode:` line (an empty one is still one), also an entry
    the owner decided (`decided by: <owner>..`) or confirmed (a `status:` clause that begins
    `confirmed by <owner>`, so `to be confirmed by <owner>` is not one)."""
    if "mode" in dec:
        return dec["mode"].strip().lower().startswith("confirmed")
    owner = owner.strip().lower()
    if not owner:
        return False
    owner_word = re.escape(owner) + WORD_END
    if re.match(owner_word, dec.get("decided by", "").strip().lower()):
        return True
    clauses = re.split(r"[,;]", dec.get("status", "").lower())
    return any(re.match(rf"confirmed by {owner_word}", clause.strip()) for clause in clauses)


def check_decision(d_id: str, g: Graph, why: str, verdict: Verdict, owner: str = "") -> None:
    dec = g.decisions.get(d_id)
    if dec is None:
        verdict.gaps.append(f"{d_id} ({why}) does not exist: write it with /loom:loom-decide")
        return
    if superseded(dec):
        ends = ", ".join(in_force(g, d_id))
        fix = (
            f"is superseded by {ends}: name {ends} in the `source:` line instead, if the requirement still holds"
            if ends
            else "is superseded, but its `superseded by:` names no decision in force: name the D that replaces it"
        )
        verdict.gaps.append(f"{d_id} ({why}) {fix}")
        return
    if dec.get("research status") == "unmeasured":
        verdict.gaps.append(  # before the confirmed check: an owner's yes does not turn a hypothesis into a result
            f"{d_id} ({why}) rests on unmeasured research: {dec['research gap']}; "
            "run the research skill, then /loom:loom-decide"
        )  # no return: a missing confirmation is a second, separate gap
    if dec.get("review status") == "open":
        verdict.gaps.append(
            f"{d_id} ({why}) changed after confirmation; the owner runs decision-confirm {d_id} --by <name>"
        )
        return
    if confirmed(dec, owner):
        return
    if one_way(dec):
        door = dec.get("door") or "no door, so one-way: an unknown door counts as one-way"
        verdict.gaps.append(
            f"{d_id} ({why}) is {dec.get('mode') or 'without a mode'} but its door is {door}: "
            f"the owner confirms it (`mode: confirmed (<who>)`) in a /loom:loom-decide round"
        )
        return
    overruled = [d for d, old in g.decisions.items() if d != d_id and confirmed(old, owner) and d_id in in_force(g, d)]
    if overruled:
        verdict.gaps.append(
            f"{d_id} ({why}) replaces {', '.join(overruled)}, which the owner confirmed: "
            f"the owner confirms {d_id} too in a /loom:loom-decide round"
        )
    else:
        verdict.notes.append(f"{d_id} ({why}) is provisional, two-way: claim allowed")


def gaps(repo: Path, root: Path, bead_id: str, bead: dict, g: Graph | None = None) -> Verdict:
    g = g if g is not None else build(repo, root)
    owner = settings(repo).owner  # from the repo file only: see config.settings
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
                if not answering:
                    # a D-entry beside the Q (`source: SC-1, D-001, Q-01`) may answer it, but only its
                    # `answers:` line says so: name it, and leave the rest to /loom:loom-decide
                    beside = [r for r in refs if r.startswith("D-") and r in g.decisions]
                    hint = f"add `answers: {ref}` to {beside[0]} if it answers it, or " if beside else ""
                    verdict.gaps.append(f"{ref} (source of {req}) has no decision: {hint}/loom:loom-decide")
                for d_id in dict.fromkeys(end for d in answering for end in in_force(g, d) or [d]):
                    check_decision(d_id, g, f"answers {ref}", verdict, owner)
            elif ref.startswith("D-"):
                check_decision(ref, g, f"source of {req}", verdict, owner)
    return verdict
