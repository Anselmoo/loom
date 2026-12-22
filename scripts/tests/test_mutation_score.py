"""The mutation-score generator itself: every site yields valid, different code."""

from __future__ import annotations

import ast
import importlib.util
import sys
import time
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("mutation_score", Path(__file__).with_name("mutation_score.py"))
assert _spec is not None and _spec.loader is not None
ms = importlib.util.module_from_spec(_spec)
sys.modules["mutation_score"] = ms  # dataclasses look the module up
_spec.loader.exec_module(ms)

SOURCE = "def f(a, b):\n    if not a and b == 1:\n        return True\n    return a in b\n"


def test_mutation_score_each_site_changes_the_code() -> None:
    count = len(ms.sites(ast.parse(SOURCE)))
    assert count == 5  # not, and, ==, True, in
    base = ast.unparse(ast.parse(SOURCE))
    mutated = {ms.mutate_source(SOURCE, i) for i in range(count)}
    assert base not in mutated and len(mutated) == count
    for code in mutated:
        ast.parse(code)


def test_mutation_score_finds_mutants_in_loomlib() -> None:
    mutants = ms.all_mutants()
    assert len(mutants) > 100
    assert all(m.rel.startswith("scripts/loomlib/") for m in mutants)


def test_mutation_score_shards_cover_every_mutant_once() -> None:
    mutants = ms.all_mutants()
    parts = [ms.shard_of(mutants, f"{i}/7") for i in range(1, 8)]
    assert sorted(m for part in parts for m in map(repr, part)) == sorted(map(repr, mutants))
    assert max(map(len, parts)) - min(map(len, parts)) <= 1
    with pytest.raises(ValueError, match="shard 8/7"):
        ms.shard_of(mutants, "8/7")


def test_mutation_score_span_is_the_statement_without_its_body() -> None:
    source = "@dec(True)\ndef f(a):\n    if (\n        a\n        == 1\n    ):\n"
    source += "        return (\n            not a\n        )\n"
    tree = ast.parse(source)
    where = ms.spans(tree)
    found = {kind: where[id(node)] for node, _, kind in ms.sites(tree)}
    assert found == {"constant True": (1, 2), "compare Eq": (3, 6), "drop not": (7, 9)}


def test_mutation_score_every_mutant_has_a_span_around_its_line() -> None:
    assert all(m.span[0] <= m.line <= m.span[1] for m in ms.all_mutants())


def test_mutation_score_runs_only_files_that_execute_the_mutant(tmp_path, monkeypatch) -> None:
    mutant = next(m for m in ms.all_mutants() if m.rel.endswith("common.py"))
    line = frozenset({mutant.span[0]})
    files = [
        ms.TestFile("slow.py", 9.0, {mutant.rel: line}),
        ms.TestFile("other.py", 0.1, {mutant.rel: frozenset({mutant.span[1] + 1})}),
        ms.TestFile("quick.py", 1.0, {mutant.rel: line}),
    ]
    ran: list[str] = []
    monkeypatch.setattr(ms, "run_file", lambda copy, name, timeout: ran.append(name) or name != "slow.py")
    assert ms.judge(mutant, files, tmp_path) is True
    assert ran == ["quick.py", "slow.py"]
    assert ms.judge(mutant, files[1:2], tmp_path) is False


def test_mutation_score_stops_a_hanging_test_file(tmp_path) -> None:
    tests = tmp_path / "scripts" / "tests"
    tests.mkdir(parents=True)
    (tests / "test_hang.py").write_text("import time\n\n\ndef test_hang():\n    time.sleep(60)\n")
    (tests / "test_ok.py").write_text("def test_ok():\n    pass\n")
    start = time.monotonic()
    assert ms.run_file(tmp_path, "test_hang.py", timeout=3) is False
    assert time.monotonic() - start < 30
    assert ms.run_file(tmp_path, "test_ok.py", timeout=60) is True
