"""The claim gate (REQ-CHAIN-01..06; D-001..D-004, D-012, D-020): a bead claims only on a
complete Brief -> REQ -> Q -> D chain, and every refusal names the missing record and its fix."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import loom


def claim(*args: str) -> int:
    return loom.main(["claim", *args, "--no-bd"])


def set_bead(repo: Path, bead_id: str, **fields: str) -> None:
    export = repo / "loom" / "work" / "beads.jsonl"
    beads = [json.loads(line) for line in export.read_text().splitlines() if line.strip()]
    for bead in beads:
        if bead["id"] == bead_id:
            bead.update(fields)
    export.write_text("\n".join(json.dumps(b) for b in beads) + "\n")


def refusal(repo: Path, capsys: pytest.CaptureFixture[str], *args: str) -> str:
    record = repo / "loom" / "evidence" / args[0] / "record.toml"
    existed = record.exists()
    capsys.readouterr()
    assert claim(*args) != 0
    assert record.exists() == existed  # a refusal opens no record
    captured = capsys.readouterr()
    return captured.out + captured.err


def edit_req(repo: Path, old: str, new: str) -> None:
    path = repo / "loom" / "requirements" / "io.md"
    path.write_text(path.read_text().replace(old, new))


def test_chain_gate_complete_chain_claims(repo: Path) -> None:
    assert claim("tl-b1n.1") == 0
    assert (repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").is_file()


def test_chain_gate_missing_req_names_it_and_the_fix(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    set_bead(repo, "tl-b1n.1", spec_id="REQ-IO-09")
    out = refusal(repo, capsys, "tl-b1n.1")
    assert "REQ-IO-09" in out and "bd update tl-b1n.1 --spec-id" in out
    set_bead(repo, "tl-b1n.1", spec_id="")
    assert "names no requirement" in refusal(repo, capsys, "tl-b1n.1")


def test_chain_gate_req_without_source(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    edit_req(repo, "- source: SC-1, Q-01\n", "- source: \n")
    out = refusal(repo, capsys, "tl-b1n.1")
    assert "REQ-IO-01 has no source" in out
    edit_req(repo, "- source: \n", "- source: SC-9\n")  # a source that names nothing real
    assert "SC-9 (source of REQ-IO-01) is not a success criterion" in refusal(repo, capsys, "tl-b1n.1")


def test_chain_gate_unanswered_question_also_through_depends_on(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "loom" / "decisions" / "D-001.md").unlink()
    out = refusal(repo, capsys, "tl-b1n.1")
    assert "Q-01" in out and "/loom:loom-decide" in out
    out = refusal(repo, capsys, "tl-two")  # REQ-IO-02 depends on REQ-IO-01, whose Q-01 is open
    assert "Q-01" in out


def test_chain_gate_door_one_way_needs_confirmed(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d001 = repo / "loom" / "decisions" / "D-001.md"
    d001.write_text(d001.read_text().replace("- mode: confirmed (t)", "- mode: provisional"))
    capsys.readouterr()
    assert claim("tl-b1n.1") == 0  # two-way and provisional: allowed and printed
    assert "provisional" in capsys.readouterr().out
    loom.main(["release", "tl-b1n.1"])
    (repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").unlink()
    d001.write_text(d001.read_text().replace("- door: two-way", "- door: one-way"))
    assert "confirmed" in refusal(repo, capsys, "tl-b1n.1")
    d001.write_text(d001.read_text().replace("- door: one-way\n", ""))  # unknown door = one-way
    assert "unknown door counts as one-way" in refusal(repo, capsys, "tl-b1n.1")


def test_chain_gate_scope_spike_types_beads_and_overrides(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "loom" / "decisions" / "D-001.md").unlink()
    assert claim("tl-b1n.1", "--spike") == 0  # a probe may come before the decision
    loom.main(["release", "tl-b1n.1"])
    set_bead(repo, "tl-doc", acceptance_criteria="`true`")
    assert claim("tl-doc", "--expect-pass") == 0  # chore: not in bead_types
    loom.main(["release", "tl-doc"])
    refusal(repo, capsys, "tl-doc", "--beads", "tl-b1n.1", "--expect-pass")  # every --beads id is gated
    assert loom.main(["override", "--who", "t", "--why", "w", "--paths", "src/", "--hours", "1"]) == 0
    refusal(repo, capsys, "tl-b1n.1")  # a paths override never matches a claim
    assert loom.main(["override", "--who", "t", "--why", "decision pending", "--branch", "*", "--hours", "1"]) == 0
    assert claim("tl-b1n.1") == 0
    state = (repo / "loom" / ".state" / "claims").glob("*.toml")
    assert any("decision pending" in p.read_text() for p in state)


@pytest.mark.parametrize("text", ["", "none", "None", "n/a"])
def test_claim_refuses_none_acceptance(repo: Path, capsys: pytest.CaptureFixture[str], text: str) -> None:
    set_bead(repo, "tl-b1n.1", acceptance_criteria=text)
    assert "bd update tl-b1n.1 --acceptance" in refusal(repo, capsys, "tl-b1n.1")
    assert claim("tl-b1n.1", "--spike") == 0  # spikes are not refused for it
    loom.main(["release", "tl-b1n.1"])
    assert claim("tl-b1n.1", "--run", "test -f src/feature.txt") == 0  # nor claims with --run


def set_d001(repo: Path, owner: str | None, **fields: str | None) -> None:
    """Rewrite D-001's fields (None removes one) and the repo's `owner` setting."""
    d001 = repo / "loom" / "decisions" / "D-001.md"
    lines = [line for line in d001.read_text().splitlines() if not any(line.startswith(f"- {k}:") for k in fields)]
    lines += [f"- {k}: {v}" for k, v in fields.items() if v is not None]
    d001.write_text("\n".join(lines) + "\n")
    loom_toml = repo / ".loom.toml"
    loom_toml.unlink(missing_ok=True)
    if owner is not None:
        loom_toml.write_text(f'[tool.loom]\nowner = "{owner}"\n')


ONE_WAY_WITHOUT_MODE = {"door": "one-way", "mode": None}


def test_owner_decided_entry_without_mode_counts_as_confirmed(repo: Path) -> None:
    set_d001(repo, "Ada", **ONE_WAY_WITHOUT_MODE, **{"decided by": "Ada, 2026-11-07, in chat"})
    assert claim("tl-b1n.1") == 0


def test_owner_confirmation_in_status_counts_as_confirmed(repo: Path) -> None:
    set_d001(
        repo,
        "Ada",
        **ONE_WAY_WITHOUT_MODE,
        **{"decided by": "Claude, per D-002; Ada to confirm", "status": "current, confirmed by Ada (D-003)"},
    )
    assert claim("tl-b1n.1") == 0


def test_owner_rule_still_refuses_provisional_agent_and_unset_owner(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # an explicit provisional mode wins over `decided by`
    set_d001(repo, "Ada", door="one-way", mode="provisional (Claude)", **{"decided by": "Ada"})
    assert "confirmed" in refusal(repo, capsys, "tl-b1n.1")
    # an agent decision without mode, and a name that only starts like the owner's
    set_d001(repo, "Ada", **ONE_WAY_WITHOUT_MODE, **{"decided by": "Claude, 2026-12-13"})
    assert "without a mode" in refusal(repo, capsys, "tl-b1n.1")
    set_d001(repo, "Ada", **ONE_WAY_WITHOUT_MODE, **{"decided by": "Adam"}, status="confirmed by Adam")
    assert "without a mode" in refusal(repo, capsys, "tl-b1n.1")
    # no owner configured: `decided by` alone confirms nothing
    set_d001(repo, None, **ONE_WAY_WITHOUT_MODE, **{"decided by": "Ada"})
    assert "without a mode" in refusal(repo, capsys, "tl-b1n.1")


def test_owner_two_way_door_with_a_reason_is_two_way(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    set_d001(repo, None, door="two-way (the step-list format is versioned)", mode="provisional")
    capsys.readouterr()
    assert claim("tl-b1n.1") == 0
    assert "provisional, two-way" in capsys.readouterr().out


def test_question_beside_a_decision_still_needs_its_own_answer(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # a D-entry on the same source line does not answer the question by itself: the refusal
    # names the D-entry to extend and /loom:loom-decide, so an agent can settle it
    set_d001(repo, None, answers=None)
    edit_req(repo, "- source: SC-1, Q-01\n", "- source: SC-1, D-001, Q-01\n")
    out = refusal(repo, capsys, "tl-b1n.1")
    assert "Q-01 (source of REQ-IO-01) has no decision" in out
    assert "`answers: Q-01` to D-001" in out
    assert "/loom:loom-decide" in out
    set_d001(repo, None, answers="Q-01")  # the answers: line settles it
    assert claim("tl-b1n.1") == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"mode": "", "decided by": "Ada"},  # an empty `- mode:` line is a mode line: the owner rule does not apply
        {"status": "provisional, to be confirmed by Ada"},
        {"status": "not confirmed by Ada"},
        {"status": "unconfirmed by Ada"},
        {"decided by": "Ada-Lovelace"},
        {"decided by": "Ada.Smith"},
        {"decided by": "Claude; Ada to confirm"},  # the owner named later on the line decided nothing
    ],
)
def test_owner_rule_refuses_near_misses(repo: Path, capsys: pytest.CaptureFixture[str], fields: dict[str, str]) -> None:
    base = {"door": "one-way", "mode": None, "decided by": "Claude", "status": None}
    set_d001(repo, "Ada", **{**base, **fields})
    assert "D-001" in refusal(repo, capsys, "tl-b1n.1")


def test_owner_rule_confirms_through_a_decision_named_in_the_source(repo: Path) -> None:
    edit_req(repo, "- source: SC-1, Q-01\n", "- source: SC-1, D-001\n")
    set_d001(repo, "Ada", **ONE_WAY_WITHOUT_MODE, **{"decided by": "Ada (D-001)"})
    assert claim("tl-b1n.1") == 0


def test_owner_is_read_from_the_repo_only(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # a process that sets the plugin option must not be able to name itself owner
    monkeypatch.setenv("CLAUDE_PLUGIN_OPTION_OWNER", "Claude")
    set_d001(repo, None, **ONE_WAY_WITHOUT_MODE, **{"decided by": "Claude"})
    assert "D-001" in refusal(repo, capsys, "tl-b1n.1")
    set_d001(repo, "Ada", **ONE_WAY_WITHOUT_MODE, **{"decided by": "Claude"})
    assert "D-001" in refusal(repo, capsys, "tl-b1n.1")


def test_confirmed_with_a_blank_owner_confirms_nothing() -> None:
    from loomlib.chain import confirmed

    assert not confirmed({"decided by": "Ada"}, "   ")
    assert not confirmed({"decided by": "Ada"}, "")
    assert not confirmed({}, "")
    assert not confirmed({"decided by": ""}, "   ")
    assert not confirmed({"decided by": "(see chat)", "status": "confirmed by "}, "")


@pytest.mark.parametrize(
    ("door", "is_one_way"),
    [
        ("two-way", False),
        ("Two-Way (the format is versioned)", False),
        ("two-way, cheap", True),  # only `two-way` or `two-way (reason)` is two-way
        ("two-way or one-way?", True),
        ("two-way, unless the format is public", True),
        ("two-wayish", True),
        ("two-way-ish", True),
        ("one-way", True),
        ("", True),
    ],
)
def test_one_way_reads_only_a_plain_two_way_door(door: str, is_one_way: bool) -> None:
    from loomlib.chain import one_way

    assert one_way({"door": door}) is is_one_way


def test_status_line_shows_the_owner_and_its_source(repo: Path) -> None:
    from loomlib.config import settings

    assert "owner = (none) (default)" in settings(repo).describe()
    (repo / ".loom.toml").write_text('[tool.loom]\nowner = "Ada"\n')
    assert "owner = Ada (repo [tool.loom])" in settings(repo).describe()


def test_owner_is_not_read_from_the_cached_options(repo: Path) -> None:
    from loomlib.config import options_cache, settings

    cache = options_cache(repo)
    assert cache is not None
    cache.write_text('owner = "Claude"\n')
    assert settings(repo).owner == ""
