"""a closed bead leaves few records, and status shows drift and line shares.

evidence/2 is record.toml with 40-line output tails plus verdict.md.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from conftest import FAILING_TEST, git, loom

EVIDENCE = Path("loom") / "evidence" / "tl-b1n.1"


def record(repo: Path) -> dict:
    return tomllib.loads((repo / EVIDENCE / "record.toml").read_text())


def test_two_files_after_a_full_cycle(repo: Path, tmp_path_factory) -> None:
    """open, amend, close and verdict leave exactly record.toml and verdict.md."""
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST, "--neighbour", "true"]) == 0
    assert loom.main(["amend", "tl-b1n.1", "--run", "test -f src/extra.txt", "--why", "found mid-bead"]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    (repo / "src" / "extra.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    report = tmp_path_factory.mktemp("v") / "verdict.md"
    report.write_text("PASS: the acceptance runs the real path\n")
    assert loom.main(["verdict", "tl-b1n.1", "PASS", "--report", str(report)]) == 0

    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == ["record.toml", "verdict.md"]
    rec = record(repo)
    assert rec["schema"] == "evidence/2"
    assert "[exit 1]" in rec["before"]["output"]
    assert "[exit 0]" in rec["after"]["output"]
    assert "[exit 0]" in rec["after"]["neighbour_output"]
    criterion = rec["criteria"][0]
    assert "[exit 1]" in criterion["before_output"] and "[exit 0]" in criterion["after_output"]


def test_two_files_output_tail_keeps_the_last_40_lines(repo: Path) -> None:
    """A long failing output is cut to its last 40 lines, so the record stays small."""
    noisy = "seq 1 500; exit 1"
    assert loom.main(["open", "tl-b1n.1", "--run", noisy]) == 0
    lines = record(repo)["before"]["output"].splitlines()
    assert len(lines) == 40
    assert lines[-1] == "[exit 1]" and "500" in lines


def test_two_files_close_with_ci_keeps_the_pipeline_line(repo: Path) -> None:
    """close --ci has no local output; its after tail is the pipeline line."""
    loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST])
    sha = git(repo, "rev-parse", "HEAD").strip()
    loom.main(["close", "tl-b1n.1", "--ci", "https://ci.example.org/p/1", "--sha", sha, "--exit", "0"])
    assert sorted(p.name for p in (repo / EVIDENCE).iterdir()) == ["record.toml"]
    assert "https://ci.example.org/p/1" in record(repo)["after"]["output"]
