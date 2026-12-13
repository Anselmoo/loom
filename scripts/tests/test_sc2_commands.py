"""an agent runs a whole bead through `loom.py`, never through `bd` itself.

`loom.py bead show <id>` prints a bead, with the file store keys deps,
notes and labels, which older store lines lack.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import loom

STORE = Path("loom") / "work" / "store.jsonl"


def new_bead(title: str) -> str:
    assert (
        loom.main(
            ["bead", "new", "--title", title, "--acceptance", "`true`", "--spec-id", "REQ-IO-01", "--paths", "src/"]
        )
        == 0
    )
    return json.loads((Path.cwd() / STORE).read_text().splitlines()[-1])["id"]


def set_keys(repo: Path, bead: str, **keys: object) -> None:
    lines = [json.loads(line) for line in (repo / STORE).read_text().splitlines()]
    for item in lines:
        if item["id"] == bead:
            item.update(keys)
    (repo / STORE).write_text("".join(json.dumps(i) + "\n" for i in lines))


def test_bead_show_prints_fields_deps_notes_labels(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first, second = new_bead("Read a header"), new_bead("Write a report")
    set_keys(repo, second, deps=[first], notes=["repro: tally a.txt prints 3 lines"], labels=["owner"])
    capsys.readouterr()
    assert loom.main(["bead", "show", second]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].split() == [second, "open", "task", "REQ-IO-01"]
    assert "title: Write a report" in out
    assert "acceptance: `true`" in out
    assert f"deps: {first}" in out
    assert "labels: owner" in out
    assert "- repro: tally a.txt prints 3 lines" in out


def test_bead_show_old_store_line_has_empty_keys(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A store line written before 0.5.0 has no deps, notes or labels; show prints them empty."""
    bead = new_bead("Old line")
    capsys.readouterr()
    assert loom.main(["bead", "show", bead]) == 0
    out = capsys.readouterr().out
    assert "deps: —" in out and "labels: —" in out and "notes: —" in out


def test_bead_show_unknown_id_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["bead", "show", "tl-nope"]) == 1
    assert "tl-nope" in capsys.readouterr().err


def test_bead_show_reads_bd_shaped_beads() -> None:
    """`bd show --json` keys a dependency by `id` and keeps notes as one string."""
    from loomlib.beads import show_lines

    bead = {
        "id": "t-bt5",
        "status": "open",
        "issue_type": "task",
        "title": "second",
        "dependencies": [{"id": "t-h6w", "title": "first", "dependency_type": "blocks"}],
        "notes": "a note\nanother note",
        "labels": ["owner"],
    }
    lines = show_lines(bead)
    assert "deps: t-h6w" in lines
    assert "- a note" in lines and "- another note" in lines
    assert "labels: owner" in lines
