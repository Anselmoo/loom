#!/usr/bin/env python3
"""Mutation score of scripts/loomlib.

Generates one mutant per mutation site with Python's ast module (comparison flipped,
and/or swapped, `not` dropped, True/False swapped), runs tests against each mutant in a
temporary copy of the plugin, and reports killed / total. The working tree is never
modified. `mutate.py` keeps its four named mutants; this script measures the whole package.

    python mutation_score.py [--sample N] [--seed S] [--shard I/N] [--jobs J] [--json PATH]

First every test file runs once, unmutated, under coverage. A mutant then meets only the test
files that execute its statement, cheapest first, until one fails; a mutant no test file
executes survives. A test file that takes far longer than unmutated hangs, which counts as killed.

--sample N draws N mutants deterministically (seeded); without it every mutant runs.
--shard I/N judges every N-th mutant, so that N machines share the work; `ratchet.py mutation`
adds the results of all shards.
Exit 1 when an unmutated test file fails in the copy; otherwise 0, and `ratchet.py mutation` judges the floor.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import json
import os
import random
import shutil
import signal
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
    span: tuple[int, int] = (0, 0)  # first and last line of the statement that holds the site


@dataclass(frozen=True)
class TestFile:
    __test__ = False  # not a test class, although pytest would collect the name
    name: str
    seconds: float  # its run time without a mutant
    lines: dict[str, frozenset[int]]  # executed lines per file of the package

    def executes(self, mutant: Mutant) -> bool:
        first, last = mutant.span
        return any(first <= line <= last for line in self.lines.get(mutant.rel, ()))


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


def spans(tree: ast.AST) -> dict[int, tuple[int, int]]:
    """id(node) -> line span of its innermost statement; a compound statement counts without its body."""
    found: dict[int, tuple[int, int]] = {}

    def visit(node: ast.AST, span: tuple[int, int]) -> None:
        if isinstance(node, ast.match_case):
            span = (node.pattern.lineno, max(node.pattern.lineno, node.body[0].lineno - 1))
        elif isinstance(node, (ast.stmt, ast.ExceptHandler)):
            first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
            body = getattr(node, "body", None)
            span = (first, max(first, body[0].lineno - 1) if body else node.end_lineno or first)
        found[id(node)] = span
        for child in ast.iter_child_nodes(node):
            visit(child, span)

    visit(tree, (0, 0))
    return found


def all_mutants(root: Path = PLUGIN) -> list[Mutant]:
    found = []
    for path in sorted((root / PACKAGE).glob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        where = spans(tree)
        for index, (node, _, kind) in enumerate(sites(tree)):
            found.append(Mutant(rel, index, getattr(node, "lineno", 0), kind, where[id(node)]))
    return found


def shard_of(mutants: list[Mutant], shard: str) -> list[Mutant]:
    """Shard I/N: every N-th mutant from the I-th on, so each shard gets a part of every file."""
    part, count = (int(x) for x in shard.split("/"))
    if not 1 <= part <= count:
        raise ValueError(f"shard {shard}: the first number runs from 1 to the second")
    return mutants[part - 1 :: count]


def plugin_copy(target: Path) -> Path:
    ignored = ("__pycache__", ".pytest_cache", ".git", ".tox", ".beads", ".ruff_cache", ".venv", "evals")
    shutil.copytree(PLUGIN, target, ignore=shutil.ignore_patterns(*ignored))
    return target


def run_file(copy: Path, name: str, timeout: float | None = None, coverage_file: Path | None = None) -> bool:
    """True when the test file passes; a run over the timeout is stopped with its child processes."""
    cmd = [sys.executable, "-m"] + (["coverage", "run", "-m"] if coverage_file else [])
    cmd += ["pytest", "-q", "-x", "-p", "no:cacheprovider", f"scripts/tests/{name}"]
    env = {**os.environ, **({"COVERAGE_FILE": str(coverage_file)} if coverage_file else {})}
    quiet = subprocess.DEVNULL
    with subprocess.Popen(cmd, cwd=copy, env=env, stdout=quiet, stderr=quiet, start_new_session=True) as process:
        try:
            return process.wait(timeout) in (0, 5)  # 5: every test of the file was deselected
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            return False


def executed_lines(folder: Path, copy: Path) -> dict[str, frozenset[int]]:
    """The lines recorded by one test file and by every process it started."""
    from coverage import CoverageData  # only the mutation run needs it, not the tests of this script

    found: dict[str, set[int]] = {}
    for path in folder.iterdir():
        data = CoverageData(str(path))
        data.read()
        for file in data.measured_files():
            full = Path(file).resolve()
            if full.is_relative_to(copy.resolve()):
                found.setdefault(full.relative_to(copy.resolve()).as_posix(), set()).update(data.lines(file) or [])
    return {rel: frozenset(lines) for rel, lines in found.items()}


def measure(name: str, copy: Path, workdir: Path) -> TestFile | None:
    """One test file without a mutant; None when it fails."""
    folder = workdir / f"coverage-{name}"
    folder.mkdir()
    start = time.monotonic()
    if not run_file(copy, name, coverage_file=folder / "data"):
        return None
    return TestFile(name, time.monotonic() - start, executed_lines(folder, copy))


def judge(mutant: Mutant, files: list[TestFile], workdir: Path) -> bool:
    """True when a test file that executes the mutant fails or hangs (killed)."""
    chosen = sorted((f for f in files if f.executes(mutant)), key=lambda f: f.seconds)
    if not chosen:
        return False
    copy = plugin_copy(workdir / f"m{mutant.rel.replace('/', '_')}_{mutant.index}")
    target = copy / mutant.rel
    target.write_text(mutate_source(target.read_text(encoding="utf-8"), mutant.index), encoding="utf-8")
    try:
        return any(not run_file(copy, f.name, timeout=60 + 5 * f.seconds) for f in chosen)
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--shard", default="1/1")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    mutants = all_mutants()
    if args.sample and args.sample < len(mutants):
        mutants = sorted(random.Random(args.seed).sample(mutants, args.sample), key=lambda m: (m.rel, m.index))
    mutants = shard_of(mutants, args.shard)
    start = time.monotonic()
    names = sorted(p.name for p in (PLUGIN / "scripts/tests").glob("test_*.py") if p.name not in TOOLING_TESTS)
    killed = []
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(args.jobs) as pool:
        clean = plugin_copy(Path(tmp) / "clean")
        measured = list(pool.map(lambda n: measure(n, clean, Path(tmp)), names))
        failing = [n for n, f in zip(names, measured, strict=True) if f is None]
        if failing:
            print(f"mutation score: unmutated tests fail in the copy: {', '.join(failing)}; fix that first")
            return 1
        files = [f for f in measured if f is not None]
        print(f"measured {len(files)} test files in {time.monotonic() - start:.0f} s", flush=True)
        for mutant, dead in zip(mutants, pool.map(lambda m: judge(m, files, Path(tmp)), mutants), strict=True):
            killed.append(dead)
            if not dead:
                why = "" if any(f.executes(mutant) for f in files) else " (no test executes it)"
                print(f"SURVIVED {mutant.rel}:{mutant.line} {mutant.kind}{why}", flush=True)
            if len(killed) % 25 == 0:
                print(f"{len(killed)}/{len(mutants)} judged, {time.monotonic() - start:.0f} s", flush=True)
    total, kills = len(mutants), sum(killed)
    seconds = time.monotonic() - start
    print(f"mutation score: {kills}/{total} killed ({100.0 * kills / total if total else 0:.1f} %) in {seconds:.0f} s")
    if args.json:
        result = {"killed": kills, "total": total, "seconds": round(seconds), "shard": args.shard}
        args.json.write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
