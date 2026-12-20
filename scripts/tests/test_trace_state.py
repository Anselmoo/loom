"""The data behind TRACE.html: one state per requirement, missing targets and stable loose ends.

`trace.req_state` is the one state function the bar, the counts, the table, the chains and the
lead times share. Loose ends gain `target` (dangling) and `state` (evidence-not-passing) while
every existing key, kind and id stays as it was, so `trace --json` readers keep working.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from tally_trace import write_tally

from loomlib import trace

REQ = "REQ-OUT-01"


def fresh_root(repo: Path) -> Path:
    """The repo's loom root, emptied, for the tally records alone."""
    shutil.rmtree(repo / "loom")
    return repo / "loom"


def graph_for(*, missing: bool, failing: bool, deferred: bool, beads: bool, passing: bool) -> trace.Graph:
    """One requirement with the given facts; beads pass unless `failing` or not `passing`."""
    g = trace.Graph(sc=["SC-1"])
    source = "SC-1, D-404" if missing else "SC-1"
    g.reqs[REQ] = {"id": REQ, "title": "a single file prints as one JSON object", "source": source}
    if deferred:
        g.reqs[REQ]["release"] = "deferred"
    if beads:
        g.beads["tally-1"] = {"id": "tally-1", "spec_id": REQ}
        g.beads["tally-2"] = {"id": "tally-2", "spec_id": REQ}
        after_1 = {"exit": 1 if failing else 0, "neighbour_exit": 0}
        g.evidence["tally-1"] = {"bead": "tally-1", "after": after_1}
        g.evidence["tally-2"] = {"bead": "tally-2", "after": {"exit": 0}} if passing else {"bead": "tally-2"}
    return g


# Decision table for the requirement state (precedence broken > deferred > done > progress > waiting).
# missing = a source or depends-on id that no record defines; failing = a bead whose after state fails.
# Unreachable rows, removed: failing without beads, and all-pass with no beads or with a failing bead.
STATE_TABLE = [
    # missing, failing, deferred, beads, all pass -> state
    (True, False, False, False, False, "broken"),
    (True, False, True, False, False, "broken"),
    (True, False, False, True, True, "broken"),
    (False, True, False, True, False, "broken"),
    (False, True, True, True, False, "broken"),
    (True, True, True, True, False, "broken"),
    (False, False, True, False, False, "deferred"),
    (False, False, True, True, True, "deferred"),
    (False, False, True, True, False, "deferred"),
    (False, False, False, True, True, "done"),
    (False, False, False, True, False, "progress"),
    (False, False, False, False, False, "waiting"),
]


@pytest.mark.parametrize(("missing", "failing", "deferred", "beads", "passing", "state"), STATE_TABLE)
def test_requirement_state_decision_table(
    missing: bool, failing: bool, deferred: bool, beads: bool, passing: bool, state: str
) -> None:
    g = graph_for(missing=missing, failing=failing, deferred=deferred, beads=beads, passing=passing)
    assert trace.req_state(g, REQ) == state
    assert trace.states(g) == {REQ: state}


@pytest.mark.parametrize(
    ("record", "ev"),
    [
        (None, "missing"),
        ({}, "open"),
        ({"park": {"reason": "x"}}, "parked"),
        ({"park": {"reason": "x"}, "after": {"exit": 1}}, "parked"),
        ({"after": {"exit": 1}}, "fail"),
        ({"after": {"exit": 0, "neighbour_exit": 2}}, "fail"),
        ({"after": {"exit": 0}}, "pass"),
    ],
)
def test_evidence_state_of_a_record(record: dict | None, ev: str) -> None:
    assert trace.evidence_state(record) == ev


def test_a_missing_depends_on_breaks_the_requirement() -> None:
    g = graph_for(missing=False, failing=False, deferred=False, beads=True, passing=True)
    g.reqs[REQ]["depends-on"] = "REQ-OUT-99"
    assert trace.req_state(g, REQ) == "broken"
    assert trace.missing_refs(g, REQ) == ["REQ-OUT-99"]


@pytest.mark.parametrize("scale", [1, 10])
def test_state_partition_sums_to_the_requirement_count(repo: Path, scale: int) -> None:
    root = fresh_root(repo)
    planted = write_tally(root, scale)
    data = trace.as_dict(trace.build(repo, root))
    assert set(data["states"]) == set(trace.STATES)
    assert sum(data["states"].values()) == planted["requirements"] == len(data["matrix"])
    by_row: dict[str, int] = {}
    for row in data["matrix"]:
        by_row[row["state"]] = by_row.get(row["state"], 0) + 1
    assert {k: v for k, v in data["states"].items() if v} == by_row
    assert data["states"]["deferred"] == len(set(planted["deferred"]) - broken_reqs(planted))
    assert data["states"]["waiting"] == len(set(planted["waiting"]) - broken_reqs(planted))


def broken_reqs(planted: dict) -> set[str]:
    return {r for refs in planted["missing"].values() for r in refs if r.startswith("REQ-")}


def test_missing_targets_group_referrers_by_the_id_they_miss(repo: Path) -> None:
    root = fresh_root(repo)
    planted = write_tally(root, 3, targets=3)
    g = trace.build(repo, root)
    groups = trace.missing_targets(g)
    assert {t["id"]: sorted(t["refs"]) for t in groups} == {k: sorted(v) for k, v in planted["missing"].items()}
    counts = [len(t["refs"]) for t in groups]
    assert counts == sorted(counts, reverse=True), "the target with the most references comes first"
    for t in groups:
        kinds = [trace.kind_of(r) for r in t["refs"]]
        assert kinds == sorted(kinds, reverse=True), "requirements before decisions among the referrers"
        assert t["type"] == ("question" if t["id"].startswith("Q-") else "decision")


def test_dangling_loose_ends_name_their_target(repo: Path) -> None:
    root = fresh_root(repo)
    planted = write_tally(root, 1, targets=2)
    g = trace.build(repo, root)
    dangling = [e for e in g.loose if e["kind"] == "dangling"]
    assert dangling and all(set(e) == {"kind", "id", "detail", "target"} for e in dangling)
    assert all(e["detail"] == f"points to {e['target']}, which does not exist" for e in dangling)
    assert {(e["target"], e["id"]) for e in dangling} == {
        (t, r) for t, refs in planted["missing"].items() for r in refs
    }


def test_evidence_loose_ends_split_failed_from_open_and_parked(repo: Path) -> None:
    root = fresh_root(repo)
    planted = write_tally(root, 1, failing=1)
    (root / "evidence" / "tally-2" / "record.toml").write_text('bead = "tally-2"\n[park]\nreason = "a fixture"\n')
    g = trace.build(repo, root)
    ends = {e["id"]: e for e in g.loose if e["kind"] == "evidence-not-passing"}
    assert {b for b, e in ends.items() if e["state"] == "failed"} == set(planted["failing"])
    assert ends["tally-2"]["state"] == "parked" and ends["tally-2"]["detail"] == "record is parked"
    assert {e["state"] for e in ends.values()} == {"failed", "parked", "open"}
    failed = ends[planted["failing"][0]]
    assert failed["detail"] == "record is after failed", "the detail text stays as before"


@pytest.mark.parametrize(
    ("ident", "kind"),
    [
        ("SC-1", 0),
        ("Q-31", 0),
        ("PM-3", 0),
        ("F-2", 0),
        ("D-284", 1),
        ("REQ-OUT-01", 2),
        ("tally-1", 3),
        ("tl-b1n.1", 3),
    ],
)
def test_kind_of_puts_every_id_in_one_lineage_column(ident: str, kind: int) -> None:
    """Goals and questions, decisions, requirements, work packages; a missing PM or F id is an origin."""
    assert trace.kind_of(ident) == kind
