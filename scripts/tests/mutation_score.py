#!/usr/bin/env python3
"""Mutation score of scripts/loomlib.

Generates one mutant per mutation site with Python's ast module (comparison flipped,
and/or swapped, `not` dropped, True/False swapped), runs the test suite against each mutant
in a temporary copy of the plugin, and reports killed / total. The working tree is never
modified. `mutate.py` keeps its four named mutants; this script measures the whole package.

    python mutation_score.py [--sample N] [--seed S] [--jobs J] [--json PATH]

--sample N draws N mutants deterministically (seeded); without it every mutant runs.
Exit 1 when the unmutated suite fails in the copy; otherwise 0, and `ratchet.py mutation` judges the floor.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
PACKAGE = "scripts/loomlib"
# tests of the pipeline tools themselves: they read repo-root files the plugin copy lacks
TOOLING_TESTS = ("test_ratchet.py", "test_mutation_score.py")

FLIP_COMPARE: dict[type, type] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}


@dataclass(frozen=True)
class Mutant:
    rel: str
    index: int  # n-th mutation site in the file, in ast.walk order
    line: int
    kind: str


def sites(tree: ast.AST) -> list[tuple[ast.AST, int, str]]:
    """Every mutation site as (node, operand index, kind), in a stable order."""
    found: list[tuple[ast.AST, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            found += [(node, i, f"compare {type(op).__name__}") for i, op in enumerate(node.ops)]
        elif isinstance(node, ast.BoolOp):
            found.append((node, 0, f"boolop {type(node.op).__name__}"))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            found.append((node, 0, "drop not"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            found.append((node, 0, f"constant {node.value}"))
    return found


class _DropNot(ast.NodeTransformer):
    def __init__(self, target: ast.AST) -> None:
        self.target = target

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:  # noqa: N802 - ast visitor name
        self.generic_visit(node)
        return node.operand if node is self.target else node


def mutate_source(source: str, index: int) -> str:
    tree = ast.parse(source)
    node, operand, kind = sites(tree)[index]
    if isinstance(node, ast.Compare):
        node.ops[operand] = FLIP_COMPARE[type(node.ops[operand])]()
    elif isinstance(node, ast.BoolOp):
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif isinstance(node, ast.Constant):
        node.value = not node.value
    elif kind == "drop not":
        tree = _DropNot(node).visit(tree)
    return ast.unparse(ast.fix_missing_locations(tree))


def all_mutants(root: Path = PLUGIN) -> list[Mutant]:
    found = []
    for path in sorted((root / PACKAGE).glob("*.py")):
        rel = path.relative_to(root).as_posix()
        for index, (node, _, kind) in enumerate(sites(ast.parse(path.read_text(encoding="utf-8")))):
            found.append(Mutant(rel, index, getattr(node, "lineno", 0), kind))
    return found


def run_suite(copy: Path) -> int:
    tests = str(copy / "scripts" / "tests")
    cmd = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-n", "2", tests]
    cmd += [f"--ignore={tests}/{name}" for name in TOOLING_TESTS]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=copy, check=False).returncode


def judge(mutant: Mutant | None, workdir: Path) -> bool:
    """True when the suite fails on the mutant (killed); None runs the unmutated baseline."""
    name = f"m{mutant.rel.replace('/', '_')}_{mutant.index}" if mutant else "baseline"
    copy = workdir / name
    shutil.copytree(
        PLUGIN,
        copy,
        ignore=shutil.ignore_patterns(
            "__pycache__", ".pytest_cache", ".git", ".tox", ".beads", ".ruff_cache", ".venv", "evals"
        ),
    )
    if mutant is not None:
        target = copy / mutant.rel
        target.write_text(mutate_source(target.read_text(encoding="utf-8"), mutant.index), encoding="utf-8")
    try:
        return run_suite(copy) != 0
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    mutants = all_mutants()
    if args.sample and args.sample < len(mutants):
        mutants = sorted(random.Random(args.seed).sample(mutants, args.sample), key=lambda m: (m.rel, m.index))
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(args.jobs) as pool:
        if judge(None, Path(tmp)):
            print("mutation score: the unmutated suite fails in the copy; fix that before judging mutants")
            return 1
        killed = list(pool.map(lambda m: judge(m, Path(tmp)), mutants))
    survivors = [m for m, k in zip(mutants, killed, strict=True) if not k]
    for m in survivors:
        print(f"SURVIVED {m.rel}:{m.line} {m.kind}")
    total, kills = len(mutants), sum(killed)
    seconds = time.monotonic() - start
    print(f"mutation score: {kills}/{total} killed ({100.0 * kills / total if total else 0:.1f} %) in {seconds:.0f} s")
    if args.json:
        args.json.write_text(json.dumps({"killed": kills, "total": total, "seconds": round(seconds)}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
