"""`loom.py bead list --order dgraph`.

Order rule under test: a bead comes after every open bead of an ancestor decision of its own
decisions (bead spec_id -> REQ `source:` D ids -> D `parents:`, transitively); beads with no D
link follow their `deps` edges; same layer -> bead id. A cycle is reported on stderr and the
list falls back to id order. Without --order the output is the store order, unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import loom

REQS = (
    "### REQ-PL-01 - root work\n- statement: r\n- source: SC-1, D-010\n- depends-on: -\n\n"
    "### REQ-PL-02 - child work\n- statement: c\n- source: D-011\n- depends-on: -\n\n"
    "### REQ-PL-03 - grandchild work\n- statement: g\n- source: D-012\n- depends-on: -\n\n"
    "### REQ-PL-08 - loop one\n- statement: l\n- source: D-020\n- depends-on: -\n\n"
    "### REQ-PL-09 - loop two\n- statement: l\n- source: D-021\n- depends-on: -\n"
)
DECISIONS = {
    "D-010": "-",
    "D-011": "D-010",
    "D-012": "D-011",
    "D-020": "D-021",
    "D-021": "D-020",
}


def setup(repo: Path, beads: list[dict]) -> None:
    """File tracker, a two-level D chain plus a D loop, and exactly `beads` in the store."""
    root = repo / "loom"
    (repo / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')
    (root / "work" / "beads.jsonl").unlink()
    (root / "requirements" / "plan.md").write_text(REQS)
    for d_id, parents in DECISIONS.items():
        (root / "decisions" / f"{d_id}.md").write_text(
            f"## {d_id} - 2026-12-13\n- decision: x\n- door: two-way\n- parents: {parents}\n"
        )
    lines = [json.dumps({"type": "feature", "status": "open", "title": b["id"], **b}) for b in beads]
    (root / "work" / "store.jsonl").write_text("\n".join(lines) + "\n")


def listing(capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, list[str], str]:
    """Run `bead list` and return exit code, the bead ids in printed order, and stderr."""
    capsys.readouterr()
    code = loom.main(["bead", "list", *extra])
    captured = capsys.readouterr()
    return code, [line.split()[0] for line in captured.out.splitlines() if line.strip()], captured.err


CHAIN = [
    {"id": "p-c", "spec_id": "REQ-PL-03"},
    {"id": "p-z", "spec_id": "REQ-PL-01"},
    {"id": "p-m"},
    {"id": "p-a", "spec_id": "REQ-PL-02"},
]


def with_status(beads: list[dict], **status: str) -> list[dict]:
    return [dict(b, status=status.get(b["id"].replace("-", "_"), b.get("status", "open"))) for b in beads]


def test_parent_decisions_beads_first_across_two_levels(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """D-012 -> D-011 -> D-010: p-z before p-a before p-c; roots by id."""
    setup(repo, CHAIN)
    code, ids, err = listing(capsys, "--order", "dgraph")
    assert code == 0 and err == ""
    assert ids == ["p-m", "p-z", "p-a", "p-c"]  # p-a sorts before p-z by id, but its parent is unbuilt


def test_grandparent_still_orders_when_middle_bead_is_closed(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Closed p-a no longer blocks, but D-012's grandparent D-010 still has unbuilt p-z."""
    setup(repo, with_status(CHAIN, p_a="closed"))
    code, ids, _ = listing(capsys, "--order", "dgraph")
    assert code == 0 and ids == ["p-m", "p-z", "p-a", "p-c"]


def test_closed_parent_bead_imposes_no_order(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """With p-z closed, D-010 is built: p-a is a first-layer bead and only p-c waits (for p-a)."""
    setup(repo, with_status(CHAIN, p_z="closed"))
    code, ids, _ = listing(capsys, "--order", "dgraph")
    assert code == 0 and ids == ["p-a", "p-m", "p-z", "p-c"]


def test_bead_dep_edge_without_d_links(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """No D link: q-a is blocked by q-b, so it waits a layer; q-b and q-c are free and sort by id."""
    setup(repo, [{"id": "q-a", "deps": ["q-b"]}, {"id": "q-c"}, {"id": "q-b"}])
    code, ids, err = listing(capsys, "--order", "dgraph")
    assert code == 0 and err == ""
    assert ids == ["q-b", "q-c", "q-a"]


def test_decision_cycle_reports_and_falls_back_to_id_order(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """D-020 <-> D-021 with open beads on both: stderr names the cycle, stdout is id order."""
    setup(repo, [{"id": "r-b", "spec_id": "REQ-PL-08"}, {"id": "r-a", "spec_id": "REQ-PL-09"}, {"id": "p-m"}])
    code, ids, err = listing(capsys, "--order", "dgraph")
    assert code == 0
    assert ids == ["p-m", "r-a", "r-b"]
    assert "cycle" in err and "r-a" in err and "r-b" in err
    assert err.isascii()


def test_dep_cycle_reports_and_falls_back(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    setup(repo, [{"id": "s-b", "deps": ["s-a"]}, {"id": "s-a", "deps": ["s-b"]}])
    code, ids, err = listing(capsys, "--order", "dgraph")
    assert code == 0 and ids == ["s-a", "s-b"] and "cycle" in err


def test_filters_apply_after_ordering(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--status and --label pick from the ordered list; the graph is judged on all beads."""
    beads = with_status(CHAIN, p_m="closed")
    beads = [dict(b, labels=["owner"]) if b["id"] in ("p-c", "p-z") else b for b in beads]
    setup(repo, beads)
    assert listing(capsys, "--order", "dgraph", "--status", "open")[1] == ["p-z", "p-a", "p-c"]
    assert listing(capsys, "--order", "dgraph", "--status", "closed")[1] == ["p-m"]
    assert listing(capsys, "--order", "dgraph", "--label", "owner")[1] == ["p-z", "p-c"]


def test_default_output_unchanged(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Without --order: store order, the same line format, byte for byte."""
    setup(repo, CHAIN)
    capsys.readouterr()
    assert loom.main(["bead", "list"]) == 0
    out = capsys.readouterr().out
    assert out == (
        "p-c            open         feature  REQ-PL-03      p-c\n"
        "p-z            open         feature  REQ-PL-01      p-z\n"
        "p-m            open         feature  -              p-m\n"
        "p-a            open         feature  REQ-PL-02      p-a\n"
    )
    capsys.readouterr()
    loom.main(["bead", "list", "--order", "dgraph"])
    ordered = capsys.readouterr().out.splitlines()
    assert sorted(ordered) == sorted(out.splitlines())  # same lines, only the order differs
