"""The mutation-score generator itself: every site yields valid, different code."""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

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
