"""The flow data behind TRACE.html: lineage links, the stage-to-stage flow, chains and lead times.

A hand-made tally graph fixes every count; the synthetic tally project checks the partitions at
scale.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from tally_trace import write_tally

from loomlib import flow, trace


def small() -> trace.Graph:
    """Two questions (Q-01 answered by D-001), D-001 and D-002, four requirements, three work packages.

    REQ-OUT-01 cites D-001 and passes (tally-1); REQ-OUT-02 cites D-001 and is open (tally-2);
    REQ-OUT-03 cites the missing D-330 and fails (tally-3); REQ-OUT-04 cites the missing Q-59
    and waits. D-002 answers nothing and no requirement cites it.
    """
    g = trace.Graph(sc=["SC-1"], goals={"SC-1": "tally --json prints the counts"})
    g.questions = {"Q-01": "Which JSON shape?", "Q-02": "Are keys sorted?"}
    g.decisions = {
        "D-001": {"id": "D-001", "title": "2026-10-03", "decision": "one object", "answers": "Q-01"},
        "D-002": {"id": "D-002", "title": "2026-10-05", "decision": "keys sorted", "answers": ""},
    }
    g.reqs = {
        "REQ-OUT-01": {"id": "REQ-OUT-01", "title": "one file prints one object", "source": "SC-1, D-001"},
        "REQ-OUT-02": {"id": "REQ-OUT-02", "title": "several files print a list", "source": "SC-1, D-001"},
        "REQ-OUT-03": {"id": "REQ-OUT-03", "title": "keys keep their order", "source": "SC-1, D-330"},
        "REQ-OUT-04": {"id": "REQ-OUT-04", "title": "a total row", "source": "SC-1, Q-59"},
    }
    for i, req in enumerate(("REQ-OUT-01", "REQ-OUT-02", "REQ-OUT-03"), 1):
        g.beads[f"tally-{i}"] = {"id": f"tally-{i}", "title": g.reqs[req]["title"], "spec_id": req}
    g.evidence = {
        "tally-1": {"bead": "tally-1", "after": {"exit": 0, "at": "2026-10-13T10:00:00Z"}},
        "tally-2": {"bead": "tally-2"},
        "tally-3": {"bead": "tally-3", "after": {"exit": 1, "at": "2026-10-20T10:00:00Z"}},
    }
    g.loose = trace.loose_ends(g, ("feature",))
    return g


def segs(columns: list[dict]) -> dict[str, list[str]]:
    return {s["key"]: s["items"] for col in columns for s in col["segs"]}


def test_lineage_links_point_up_one_stage_and_keep_missing_ids() -> None:
    lin = flow.lineage(small())
    rec = {r[0]: r for r in lin["records"]}
    assert rec["D-001"][1:] == [1, "one object", "cited", ["Q-01"]]
    assert rec["REQ-OUT-03"][1:] == [2, "keys keep their order", "broken", ["SC-1", "D-330"]]
    assert rec["tally-3"][1:] == [3, "keys keep their order", "fail", ["REQ-OUT-03"]]
    assert rec["Q-02"][3] == "open" and rec["SC-1"][3] == "goal" and rec["D-002"][3] == "uncited"
    assert lin["missing"] == {"D-330": ["REQ-OUT-03"], "Q-59": ["REQ-OUT-04"]}


def test_flow_columns_split_each_stage_by_state() -> None:
    cols = flow.flow_columns(small())
    assert [c["stage"] for c in cols] == ["Questions", "Decisions", "Requirements", "Work packages"]
    s = segs(cols)
    assert s["q-answered"] == ["Q-01"] and s["q-open"] == ["Q-02"] and s["q-missing"] == ["Q-59"]
    assert s["d-cited"] == ["D-001"] and s["d-uncited"] == ["D-002"] and s["d-missing"] == ["D-330"]
    assert s["state:done"] == ["REQ-OUT-01"] and s["state:progress"] == ["REQ-OUT-02"]
    assert s["state:broken"] == ["REQ-OUT-03", "REQ-OUT-04"] and s["state:waiting"] == []
    assert s["wp-pass"] == ["tally-1"] and s["wp-open"] == ["tally-2"] and s["wp-fail"] == ["tally-3"]


def test_flow_bands_count_linked_records_on_both_ends() -> None:
    """A band from A to B: how many of A feed B (src), and how many of B come from A (dst)."""
    g = small()
    bands = {(b["a"], b["b"]): (b["src"], b["dst"]) for b in flow.flow_bands(g, flow.flow_columns(g))}
    assert bands == {
        ("q-answered", "d-cited"): (1, 1),
        ("d-cited", "state:done"): (1, 1),
        ("d-cited", "state:progress"): (1, 1),
        ("d-missing", "state:broken"): (1, 1),
        ("state:done", "wp-pass"): (1, 1),
        ("state:progress", "wp-open"): (1, 1),
        ("state:broken", "wp-fail"): (1, 1),
    }


def test_filter_keys_name_every_flow_block_a_requirement_belongs_to() -> None:
    keys = flow.filter_keys(small())
    assert keys["REQ-OUT-01"] == ["q-answered", "d-cited", "state:done", "wp-pass"]
    assert keys["REQ-OUT-03"] == ["d-missing", "state:broken", "wp-fail"]
    assert keys["REQ-OUT-04"] == ["q-missing", "state:broken"]


@pytest.mark.parametrize("scale", [1, 10])
def test_flow_columns_partition_their_records(repo: Path, scale: int) -> None:
    shutil.rmtree(repo / "loom")
    write_tally(repo / "loom", scale)
    g = trace.build(repo, repo / "loom")
    cols = flow.flow_columns(g)
    missing = {t["id"] for t in trace.missing_targets(g)}
    totals = [
        len(g.questions) + len([m for m in missing if trace.kind_of(m) == 0]),
        len(g.decisions) + len([m for m in missing if trace.kind_of(m) == 1]),
        len(g.reqs),
        len(g.beads),
    ]
    for col, total in zip(cols, totals, strict=True):
        items = [i for s in col["segs"] for i in s["items"]]
        assert len(items) == len(set(items)) == total, col["stage"]


def test_chain_per_goal_marks_the_first_missing_link_and_whether_it_is_broken() -> None:
    (chain,) = flow.sc_chains(small())
    steps = {s["stage"]: s for s in chain["steps"]}
    assert steps["Questions"]["ids"] == ["Q-01", "Q-59"] and not steps["Questions"]["done"]
    assert steps["Decisions"]["ids"] == ["D-001", "D-330"]
    assert chain["first_missing"] == 0 and chain["broken"], "Q-59 does not exist: broken at the questions"
    assert chain["title"] == "tally --json prints the counts"


def test_a_goal_without_requirements_has_no_done_step_after_requirements() -> None:
    """No requirement names SC-2: the chain stops at Requirements, and nothing after it counts as done."""
    g = small()
    g.sc.append("SC-2")
    chain = flow.sc_chains(g)[1]
    steps = {s["stage"]: s["done"] for s in chain["steps"]}
    assert chain["sc"] == "SC-2" and chain["first_missing"] == 2 and not chain["broken"]
    assert steps == {
        "Questions": True,
        "Decisions": True,
        "Requirements": False,
        "Work packages": False,
        "Evidence": False,
    }


def test_lead_times_from_the_first_decision_to_passing_evidence() -> None:
    rows = {r["req"]: r for r in flow.lead_times(small(), "2026-10-31")}
    assert rows["REQ-OUT-01"] == {
        "req": "REQ-OUT-01",
        "title": "one file prints one object",
        "state": "done",
        "start": "2026-10-03",
        "end": "2026-10-13",
        "days": 10,
    }
    assert rows["REQ-OUT-02"]["days"] == 28 and rows["REQ-OUT-02"]["end"] is None
    assert "REQ-OUT-04" not in rows, "no dated decision: no lead time"


@pytest.mark.parametrize(
    ("days", "bin_index"),
    [(0, 0), (3, 0), (4, 1), (7, 1), (8, 2), (14, 2), (15, 3), (21, 3), (22, 4), (45, 5), (46, 6)],
)
def test_histogram_bins_at_their_edges(days: int, bin_index: int) -> None:
    counts = flow.histogram([days])
    assert counts[bin_index] == 1 and sum(counts) == 1
