"""POC — not production code, may be deleted.

Acceptance criterion 5: `loom.py trace --strict` exits 1 and names the REQ that has no bead;
on the complete fixture it exits 0. Plus one test per loose-end rule.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from conftest import git, loom

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "complete"


@pytest.fixture
def chain(repo: Path) -> Path:
    shutil.rmtree(repo / "loom")
    shutil.copytree(FIXTURE, repo / "loom")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: chain fixture")
    return repo / "loom"


def trace_json(capsys: pytest.CaptureFixture[str]) -> dict:
    capsys.readouterr()
    assert loom.main(["trace", "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def kinds(data: dict) -> set[tuple[str, str]]:
    return {(e["kind"], e["id"]) for e in data["loose_ends"]}


def test_complete_fixture_has_no_loose_ends(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["trace", "--strict"]) == 0
    assert "no loose ends" in capsys.readouterr().out


def test_req_without_bead_fails_strict_and_is_named(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with (chain / "requirements" / "io.md").open("a") as handle:
        handle.write(
            "\n### REQ-IO-03 — Read TSV\n- statement: tabs work\n- source: SC-1\n"
            "- acceptance: [1] (`true`)\n- depends-on: —\n- release: 0.2\n"
        )
    capsys.readouterr()
    assert loom.main(["trace", "--strict"]) == 1
    out = capsys.readouterr().out
    assert "LOOSE req-without-bead: REQ-IO-03" in out
    assert loom.main(["trace"]) == 0  # without --strict it reports and passes


def test_deferred_req_is_not_loose(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ("req-without-bead", "REQ-IO-02") not in kinds(trace_json(capsys))


def test_uncited_decision(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (chain / "decisions" / "D-002.md").write_text("## D-002 — 2026-12-12\n- decision: x\n- answers: Q-01\n")
    assert ("decision-uncited", "D-002") in kinds(trace_json(capsys))


def test_question_without_decision(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with (chain / "BRIEF.md").open("a") as handle:
        handle.write("- Q-02: Which encodings? — default: utf-8\n")
    assert ("question-unanswered", "Q-02") in kinds(trace_json(capsys))


def test_bead_without_req_only_for_watched_types(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with (chain / "work" / "beads.jsonl").open("a") as handle:
        handle.write(json.dumps({"id": "tl-orph", "title": "x", "issue_type": "bug"}) + "\n")
    found = kinds(trace_json(capsys))
    assert ("bead-without-req", "tl-orph") in found
    assert ("bead-without-req", "tl-doc") not in found  # chore: not in bead_types


def test_evidence_without_passing_after(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    record = chain / "evidence" / "tl-b1n.1" / "record.toml"
    record.write_text(record.read_text().replace("exit = 0", "exit = 3"))
    assert ("evidence-not-passing", "tl-b1n.1") in kinds(trace_json(capsys))


def test_pm_without_change(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pm = chain / "postmortems" / "PM-001.md"
    pm.write_text(pm.read_text().replace("- change: test tests/test_bom.py in the fast suite", "- change: "))
    assert ("pm-without-change", "PM-001") in kinds(trace_json(capsys))


def test_dangling_link(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    req = chain / "requirements" / "io.md"
    req.write_text(req.read_text().replace("- source: SC-1, D-001", "- source: SC-1, D-001, D-099"))
    assert ("dangling", "REQ-IO-01") in kinds(trace_json(capsys))


def test_matrix_links_req_to_decision_bead_evidence_and_pm(chain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    row = next(r for r in trace_json(capsys)["matrix"] if r["req"] == "REQ-IO-01")
    assert row["decisions"] == ["D-001"]
    assert row["beads"] == ["tl-b1n.1"]
    assert row["evidence"] == {"tl-b1n.1": "pass"}
    assert row["pms"] == ["PM-001"]


def test_html_report_is_written_and_offline(chain: Path) -> None:
    assert loom.main(["trace", "--html"]) == 0
    page = (chain / "reports" / "TRACE.html").read_text()
    assert "REQ-IO-01" in page and "/*LOOM_DATA*/" not in page
    # no network loads (src/href to http(s), fetch, import); the SVG namespace string is not a load.
    body = page
    assert not re.search(r"""(src|href)\s*=\s*["']https?:|\bfetch\s*\(|\bimport\s*\(""", body)


def test_trace_ignore_in_progress_skips_the_claimed_and_parked_records(
    chain: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """the chain env does not count the bead being closed nor parked beads as loose ends."""
    from loomlib.claims import write_claim

    record = chain / "evidence" / "tl-b1n.1" / "record.toml"
    failing = record.read_text().replace("exit = 0", "exit = 3")
    record.write_text(failing)
    assert loom.main(["trace", "--strict", "--ignore-in-progress"]) == 1  # failing, not claimed, not parked
    claim = write_claim(chain.parent, chain, {"bead": "tl-b1n.1", "beads": ["tl-b1n.1"], "mode": "bead"})
    capsys.readouterr()
    assert loom.main(["trace", "--strict", "--ignore-in-progress"]) == 0
    assert loom.main(["trace", "--strict"]) == 1  # the full gate still sees it
    claim.unlink()
    record.write_text(failing + '\n[park]\nreason = "waiting"\nat = "2026-12-12T00:00:00Z"\n')
    assert loom.main(["trace", "--strict", "--ignore-in-progress"]) == 0
    assert loom.main(["trace", "--strict"]) == 1
