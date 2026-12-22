"""Shrink-only floors."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("ratchet", Path(__file__).with_name("ratchet.py"))
assert _spec is not None and _spec.loader is not None
ratchet = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ratchet)


@pytest.fixture
def floor_60(monkeypatch) -> None:
    """A fixed floor, so that raising the real one in ratchets.toml breaks no test of the arithmetic."""
    monkeypatch.setattr(ratchet, "floors", lambda: {"coverage": 85.0, "mutation": 60.0})


def test_ratchet_floors_are_at_least_the_owner_numbers() -> None:
    current = ratchet.floors()
    assert current["coverage"] >= 85.0 and current["mutation"] >= 75.0


def test_ratchet_refuses_a_lowered_or_removed_floor() -> None:
    before = {"coverage": 85.0, "mutation": 60.0}
    assert ratchet.lowered({"coverage": 86.0, "mutation": 60.0}, before) == []
    assert ratchet.lowered({"coverage": 84.9, "mutation": 60.0}, before) == ["coverage"]
    assert ratchet.lowered({"coverage": 85.0}, before) == ["mutation"]


def test_ratchet_fails_below_the_floor_and_passes_at_it() -> None:
    floors = {"coverage": 85.0, "mutation": 60.0}
    assert ratchet.below("coverage", 84.99, floors) is not None
    assert ratchet.below("coverage", 85.0, floors) is None
    assert ratchet.below("mutation", 59.0, floors) is not None


def test_ratchet_mutation_score_from_counts(capsys, floor_60) -> None:
    assert ratchet.main(["mutation", "6", "10"]) == 0
    assert ratchet.main(["mutation", "5", "10"]) == 1
    assert "below its floor" in capsys.readouterr().out


def test_ratchet_mutation_score_from_json(tmp_path, capsys, floor_60) -> None:
    result = tmp_path / "mutation.json"
    result.write_text('{"killed": 7, "total": 10, "seconds": 1}')
    assert ratchet.main(["mutation", str(result)]) == 0


def test_ratchet_adds_all_mutation_shards_and_refuses_a_missing_one(tmp_path, capsys, floor_60) -> None:
    names = []
    for part, killed in ((1, 9), (2, 4)):
        names.append(str(tmp_path / f"{part}.json"))
        Path(names[-1]).write_text(f'{{"killed": {killed}, "total": 10, "shard": "{part}/2"}}')
    assert ratchet.main(["mutation", *names]) == 0
    assert "65.0 %" in capsys.readouterr().out
    assert ratchet.main(["mutation", names[0]]) == 1
    assert "incomplete" in capsys.readouterr().err
    assert ratchet.main(["mutation"]) == 1
