"""Tracker without bd."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import git, loom


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str]:
    capsys.readouterr()
    try:
        code = loom.main(list(argv))
    except SystemExit as stop:
        code = int(stop.code or 0)
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_tracker_file_full_chain_without_bd(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """One chain in a repo without bd: bead new -> claim refusals (file mode) -> claim -> close."""
    (repo / ".loom.toml").write_text('tracker = "file"\nwatch = "src/"\n')
    export = (repo / "loom" / "work" / "beads.jsonl").read_text()
    code, out = run(
        capsys,
        "bead",
        "new",
        "--paths",
        "src/",
        "--title",
        "Orphan",
        "--type",
        "feature",
        "--spec-id",
        "REQ-IO-09",
        "--acceptance",
        "it works (`test -f src/orphan.txt`)",
    )
    orphan = out.strip()
    assert code == 0 and orphan
    code, out = run(capsys, "bead", "claim", orphan)
    assert code != 0 and "REQ-IO-09" in out  # c's refusal, in file mode
    code, out = run(
        capsys,
        "bead",
        "new",
        "--paths",
        "src/",
        "--title",
        "Header",
        "--type",
        "feature",
        "--spec-id",
        "REQ-IO-01",
        "--acceptance",
        "none",
    )
    code, out = run(capsys, "bead", "claim", out.strip())
    assert code != 0 and "no acceptance" in out
    code, out = run(
        capsys,
        "bead",
        "new",
        "--paths",
        "src/",
        ".loom.toml",  # the test writes it before the claim
        "--title",
        "Read header",
        "--type",
        "feature",
        "--spec-id",
        "REQ-IO-01",
        "--acceptance",
        "header read (`test -f src/header.txt`)",
    )
    bead = out.strip()
    assert run(capsys, "bead", "claim", bead)[0] == 0
    store = [json.loads(x) for x in (repo / "loom" / "work" / "store.jsonl").read_text().splitlines()]
    assert {s["id"]: s["status"] for s in store}[bead] == "in_progress"
    (repo / "src" / "header.txt").write_text("ok\n")
    assert run(capsys, "close", bead)[0] == 0
    assert run(capsys, "bead", "close", bead, "--reason", "done")[0] == 0
    code, out = run(capsys, "bead", "list", "--status", "closed")
    assert bead in out and orphan not in out
    assert (repo / "loom" / "work" / "beads.jsonl").read_text() == export  # the bd export is never written
    git(repo, "status")  # still a working repo


def test_tracker_bd_routes_every_command_through_bd(
    repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (repo / ".loom.toml").write_text('tracker = "bd"\nwatch = "src/"\n')
    bin_dir = tmp_path_factory.mktemp("fakebd")
    log = bin_dir / "calls.txt"
    (bin_dir / "bd").write_text(f'#!/bin/sh\necho "$@" >> {log}\n[ "$1" = create ] && echo fx-1\nexit 0\n')
    (bin_dir / "bd").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    created = run(
        capsys, "bead", "new", "--title", "T", "--spec-id", "REQ-IO-01", "--acceptance", "`true`", "--paths", "src/"
    )
    assert created[1].strip() == "fx-1"
    assert run(capsys, "bead", "update", "fx-1", "--spec-id", "REQ-IO-02")[0] == 0
    assert run(capsys, "bead", "close", "fx-1", "--reason", "merged")[0] == 0
    calls = log.read_text()
    assert "create T --silent" in calls and "--spec-id REQ-IO-01" in calls
    assert "update fx-1 --spec-id REQ-IO-02" in calls and "close fx-1 --reason merged" in calls
    assert not (repo / "loom" / "work" / "store.jsonl").exists()


def test_setup_step_never_overwrites_agent_files(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "CLAUDE.md").write_text("# Mine\nkeep this\n")
    (repo / ".loom.toml").write_text('tracker = "bd"\n')
    code, out = run(capsys, "setup")
    assert code == 0 and "bd init --skip-agents --skip-hooks" in out
    claude = (repo / "CLAUDE.md").read_text()
    assert claude.startswith("# Mine\nkeep this\n") and "/loom:loom-close" in claude
    assert "/loom:loom-claim" in (repo / "AGENTS.md").read_text()
    run(capsys, "setup")
    assert (repo / "CLAUDE.md").read_text() == claude  # idempotent
    (repo / ".beads").mkdir()
    run(capsys, "setup")
    assert "/loom:loom-claim" in (repo / ".beads" / "PRIME.md").read_text()
    (repo / ".beads" / "PRIME.md").write_text("mine\n")
    run(capsys, "setup")
    assert (repo / ".beads" / "PRIME.md").read_text() == "mine\n"
    (repo / ".loom.toml").write_text('tracker = "file"\n')
    assert "bd init" not in run(capsys, "setup")[1]


def test_status_warns_bd_close_but_not_when_negated(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "CLAUDE.md").write_text("Finish with `bd close <id>`.\nNever `bd close`; use /loom:loom-close.\n")
    (repo / "AGENTS.md").write_text("Claim: bd update <id> --claim\n")
    out = run(capsys, "status")[1]
    assert "CLAUDE.md:1" in out and "CLAUDE.md:2" not in out and "AGENTS.md:1" in out
