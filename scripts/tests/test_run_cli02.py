"""`L bead dep`, `L bead note` and `L park --owner`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import loom


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str]:
    """Run loom.py in-process and return its exit code and combined output."""
    capsys.readouterr()
    try:
        code = loom.main(list(argv))
    except SystemExit as stop:
        code = int(stop.code or 0)
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def file_tracker(repo: Path) -> None:
    """Switch the fixture repo to the built-in file store."""
    (repo / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')


def new(capsys: pytest.CaptureFixture[str], title: str, spec: str, accept: str = "`test -f src/x.txt`") -> str:
    """Create a feature bead in the file store and return its id."""
    code, out = run(
        capsys,
        "bead",
        "new",
        "--paths",
        "src/",
        ".loom.toml",
        "--title",
        title,
        "--type",
        "feature",
        "--spec-id",
        spec,
        "--acceptance",
        accept,
    )
    assert code == 0, out
    return out.strip()


def store(repo: Path) -> dict[str, dict]:
    """The file store keyed by bead id."""
    lines = (repo / "loom" / "work" / "store.jsonl").read_text().splitlines()
    return {item["id"]: item for item in (json.loads(x) for x in lines if x.strip())}


def order_ends(capsys: pytest.CaptureFixture[str], bead: str) -> list[dict]:
    """The bead-order-vs-depends-on loose ends trace reports for one bead."""
    code, out = run(capsys, "trace", "--json")
    assert code == 0, out
    return [e for e in json.loads(out)["loose_ends"] if e["kind"] == "bead-order-vs-depends-on" and e["id"] == bead]


def test_bead_dep_then_show_and_trace_see_the_edge(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    earlier = new(capsys, "Header", "REQ-IO-01")
    later = new(capsys, "Second", "REQ-IO-02")
    assert order_ends(capsys, later)  # REQ-IO-02 depends on REQ-IO-01, no edge yet
    code, out = run(capsys, "bead", "dep", later, earlier)
    assert code == 0, out
    assert later in out and earlier in out
    run(capsys, "bead", "dep", later, earlier)
    assert store(repo)[later]["deps"] == [earlier]  # no duplicates
    assert "deps" not in store(repo)[earlier] or store(repo)[earlier]["deps"] == []
    assert f"deps: {earlier}" in run(capsys, "bead", "show", later)[1]
    assert order_ends(capsys, later) == []


def test_bead_dep_refuses_a_self_edge(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    bead = new(capsys, "Header", "REQ-IO-01")
    code, out = run(capsys, "bead", "dep", bead, bead)
    assert code != 0 and "itself" in out
    assert "deps" not in store(repo)[bead]


def test_bead_note_twice_then_show_lists_both(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    bead = new(capsys, "Header", "REQ-IO-01")
    assert run(capsys, "bead", "note", bead, "first finding")[0] == 0
    assert run(capsys, "bead", "note", bead, "second finding")[0] == 0
    assert store(repo)[bead]["notes"] == ["first finding", "second finding"]
    out = run(capsys, "bead", "show", bead)[1]
    assert "- first finding\n- second finding" in out


def test_park_owner_labels_owner_and_blocks(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    bead = new(capsys, "Header", "REQ-IO-01", "header read (`test -f src/header.txt`)")
    other = new(capsys, "Second", "REQ-IO-02")
    assert run(capsys, "claim", bead)[0] == 0
    code, out = run(capsys, "park", bead, "--reason", "owner call", "--owner")
    assert code == 0, out
    assert store(repo)[bead]["status"] == "blocked" and store(repo)[bead]["labels"] == ["owner"]
    listed = run(capsys, "bead", "list", "--label", "owner")[1]
    assert bead in listed and other not in listed
    assert "blocked" in listed
    record = (repo / "loom" / "evidence" / bead / "record.toml").read_text()
    assert "[park]" in record and "owner call" in record
    assert not list((repo / "loom" / ".state").glob("claims/*.toml"))  # claim released


def test_park_without_owner_leaves_status_and_labels(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    bead = new(capsys, "Header", "REQ-IO-01", "header read (`test -f src/header.txt`)")
    assert run(capsys, "claim", bead)[0] == 0
    assert run(capsys, "park", bead, "--reason", "later")[0] == 0
    assert store(repo)[bead]["status"] == "in_progress" and "labels" not in store(repo)[bead]
    assert bead not in run(capsys, "bead", "list", "--label", "owner")[1]


def test_older_store_line_without_new_keys_still_works(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_tracker(repo)
    path = repo / "loom" / "work" / "store.jsonl"
    old = {
        "id": "old-1",
        "title": "Old",
        "type": "feature",
        "status": "open",
        "acceptance": "it works (`test -f src/old.txt`)",
        "spec_id": "REQ-IO-01",
    }
    path.write_text(json.dumps(old) + "\n")
    out = run(capsys, "bead", "show", "old-1")[1]
    assert "deps: —" in out and "labels: —" in out and "notes: —" in out
    assert run(capsys, "bead", "dep", "old-1", "tl-b1n.1")[0] == 0
    assert run(capsys, "bead", "note", "old-1", "kept")[0] == 0
    assert run(capsys, "claim", "old-1")[0] == 0
    assert run(capsys, "park", "old-1", "--reason", "ask", "--owner")[0] == 0
    item = store(repo)["old-1"]
    assert item["deps"] == ["tl-b1n.1"] and item["notes"] == ["kept"] and item["labels"] == ["owner"]
    assert item["status"] == "blocked"


def test_bd_tracker_routes_dep_note_and_park_owner_through_bd(
    repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (repo / ".loom.toml").write_text('tracker = "bd"\nwatch = "src/"\n')
    assert run(capsys, "claim", "tl-b1n.1", "--no-bd")[0] == 0  # bd not on PATH yet: the export answers
    bin_dir = tmp_path_factory.mktemp("fakebd")
    log = bin_dir / "calls.txt"
    shown = json.dumps([{"id": "tl-b1n.1", "notes": "first"}])
    (bin_dir / "bd").write_text(
        f"#!/bin/sh\nprintf '%s|' \"$@\" >> {log}\necho >> {log}\n[ \"$1\" = show ] && echo '{shown}'\nexit 0\n"
    )
    (bin_dir / "bd").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    assert run(capsys, "bead", "dep", "tl-two", "tl-b1n.1")[0] == 0
    assert run(capsys, "bead", "note", "tl-b1n.1", "second")[0] == 0
    assert run(capsys, "park", "tl-b1n.1", "--reason", "owner call", "--owner")[0] == 0
    calls = log.read_text()
    assert "dep|add|tl-two|tl-b1n.1|" in calls
    assert "update|tl-b1n.1|--notes|first\nsecond|" in calls  # existing notes kept, new line appended
    assert "update|tl-b1n.1|--add-label|owner|--status|blocked|" in calls
    assert not (repo / "loom" / "work" / "store.jsonl").exists()
