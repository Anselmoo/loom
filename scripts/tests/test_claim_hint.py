"""A soft worktree hint at claim: two beads in one checkout get a note, never a refusal.

Claim files live in the checkout's own `<root>/.state/claims/`, so a claim file for another
bead there means two beads share this checkout. Claim still succeeds; it prints the exact
`git worktree add` command that gives the new bead its own checkout. Creating the worktree
stays outside loom.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import git, loom

HINT = "git worktree add .claude/worktrees/tl-two -b bead/tl-two"


def claim(capsys: pytest.CaptureFixture[str], bead: str) -> str:
    capsys.readouterr()
    assert loom.main(["claim", bead, "--no-bd"]) == 0
    return capsys.readouterr().out


def test_second_bead_on_the_same_branch_gets_the_hint(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(capsys, "tl-b1n.1")
    out = claim(capsys, "tl-two")
    assert "tl-b1n.1" in out and "replaces" in out
    assert HINT in out


def test_second_bead_on_another_branch_of_the_same_checkout_gets_the_hint(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    claim(capsys, "tl-b1n.1")
    git(repo, "checkout", "-qb", "slice/tl-two")
    out = claim(capsys, "tl-two")
    assert "tl-b1n.1" in out and "this checkout" in out
    assert HINT in out


def test_claiming_the_same_bead_again_prints_no_hint(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    claim(capsys, "tl-b1n.1")
    assert "git worktree add" not in claim(capsys, "tl-b1n.1")


def test_first_claim_prints_no_hint(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert "git worktree add" not in claim(capsys, "tl-b1n.1")


@pytest.mark.parametrize(
    "content", ['bead = "tl-old"\n', "bead = 123\n", "not toml ["], ids=["unsealed", "not-a-string", "broken"]
)
def test_an_unsealed_or_broken_claim_file_neither_hints_nor_crashes(
    repo: Path, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    """A claim file loom did not write (no seal) is not a claim: no hint, and claim still works."""
    stray = repo / "loom" / ".state" / "claims" / "slice__old.toml"
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text(content)
    assert "git worktree add" not in claim(capsys, "tl-b1n.1")
