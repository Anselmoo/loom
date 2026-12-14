"""loom-8, REQ-GATE-01, D-004, D-012: `L close` refuses a third run.

close counts its runs in record.toml `[close] runs` and mirrors the count in `[pace] closes`.
Runs 1 and 2 go through; run 3 exits 2 before it runs anything and prints one stderr line that
ends with the park command. A refused off-scope close does not count. Claiming a parked bead
resets the count to 0.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from conftest import git, loom

BEAD = "tl-b1n.1"
RECORD = Path("loom") / "evidence" / BEAD / "record.toml"
PARK_TAIL = f"park: /loom:loom-close park {BEAD} <reason>"


@pytest.fixture
def marker(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A file outside the repo that the acceptance command appends to on every run."""
    return tmp_path_factory.mktemp("m") / "runs.log"


def counting_run(marker: Path) -> str:
    return f"echo run >> {marker}; test -f src/feature.txt"


def runs_of(marker: Path) -> int:
    return len(marker.read_text().splitlines()) if marker.is_file() else 0


def record(repo: Path) -> dict:
    return tomllib.loads((repo / RECORD).read_text())


def test_third_close_exits_2_and_runs_nothing(repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert loom.main(["open", BEAD, "--run", counting_run(marker), "--neighbour", f"echo n >> {marker}"]) == 0
    assert runs_of(marker) == 1
    assert loom.main(["close", BEAD]) == 1
    rec = record(repo)
    assert rec["close"]["runs"] == 1 and rec["pace"]["closes"] == 1
    (repo / "src" / "feature.txt").write_text("done\n")
    assert loom.main(["close", BEAD]) == 0
    rec = record(repo)
    assert rec["close"]["runs"] == 2 and rec["pace"]["closes"] == 2
    seen = runs_of(marker)
    before = (repo / RECORD).read_bytes()
    capsys.readouterr()

    assert loom.main(["close", BEAD]) == 2

    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1
    assert err.strip().endswith(PARK_TAIL)
    assert runs_of(marker) == seen
    assert (repo / RECORD).read_bytes() == before


def test_third_close_refused_again_on_a_fourth_try(repo: Path, marker: Path) -> None:
    assert loom.main(["open", BEAD, "--run", counting_run(marker)]) == 0
    assert loom.main(["close", BEAD]) == 1
    assert loom.main(["close", BEAD]) == 1
    assert loom.main(["close", BEAD]) == 2
    assert loom.main(["close", BEAD]) == 2
    assert record(repo)["close"]["runs"] == 2


def test_third_close_counts_a_ci_close(repo: Path, marker: Path) -> None:
    assert loom.main(["open", BEAD, "--run", counting_run(marker)]) == 0
    sha = git(repo, "rev-parse", "HEAD").strip()
    ci = ["close", BEAD, "--ci", "https://ci.example.org/p/1", "--sha", sha, "--exit", "1"]
    assert loom.main(ci) == 1
    assert loom.main(ci) == 1
    assert record(repo)["close"]["runs"] == 2
    assert loom.main(ci) == 2


def test_third_close_not_reached_by_refused_off_scope_runs(
    repo: Path, marker: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        loom.main(
            [
                "bead",
                "new",
                "--title",
                "T",
                "--acceptance",
                "`test -f src/feature.txt`",
                "--spec-id",
                "REQ-IO-01",
                "--paths",
                "src/",
            ]
        )
        == 0
    )
    bead = capsys.readouterr().out.strip().splitlines()[-1]
    path = repo / "loom" / "evidence" / bead / "record.toml"
    assert loom.main(["open", bead, "--run", counting_run(marker)]) == 0
    (repo / "docs" / "x.md").write_text("doc\nchanged outside the bead's paths\n")
    git(repo, "commit", "-qam", "docs: x")  # committed, so it is the bead's change
    for _ in range(3):
        assert loom.main(["close", bead]) == 2
    assert "close" not in tomllib.loads(path.read_text())
    assert runs_of(marker) == 1

    assert loom.main(["close", bead, "--off-scope", "the doc names it"]) == 1
    assert tomllib.loads(path.read_text())["close"]["runs"] == 1
    assert runs_of(marker) == 2


def test_third_close_count_resets_when_a_parked_bead_is_claimed(repo: Path, marker: Path) -> None:
    assert loom.main(["claim", BEAD, "--run", counting_run(marker)]) == 0
    assert loom.main(["close", BEAD]) == 1
    assert loom.main(["close", BEAD]) == 1
    assert loom.main(["close", BEAD]) == 2
    assert loom.main(["park", BEAD, "--reason", "two closes failed"]) == 0
    assert record(repo)["close"]["runs"] == 2

    assert loom.main(["claim", BEAD]) == 0
    rec = record(repo)
    assert rec["close"]["runs"] == 0 and rec["pace"]["closes"] == 0

    seen = runs_of(marker)
    assert loom.main(["close", BEAD]) == 1
    assert runs_of(marker) == seen + 1
    assert record(repo)["close"]["runs"] == 1
