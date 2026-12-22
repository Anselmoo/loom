#!/usr/bin/env python3
"""Shrink-only floors for coverage and mutation score.

    python ratchet.py coverage [pytest args]   # reads `coverage report --format=total`
    python ratchet.py mutation <killed> <total> | <mutation_score.py --json file of every shard>
    python ratchet.py floors                   # no floor lower than in HEAD or HEAD^

The floors live in `ratchets.toml` at the repo root. A check fails when the measured value is
below its floor, or when a floor is lower than the committed one: floors may only go up.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FLOORS = REPO / "ratchets.toml"


def floors(text: str | None = None) -> dict[str, float]:
    data = tomllib.loads(text if text is not None else FLOORS.read_text(encoding="utf-8"))
    return {key: float(value) for key, value in data.items()}


def committed_floors(repo: Path = REPO) -> list[tuple[str, dict[str, float]]]:
    """The floors as committed at HEAD and HEAD^, where those exist."""
    found = []
    for ref in ("HEAD", "HEAD^"):
        out = subprocess.run(
            ["git", "show", f"{ref}:ratchets.toml"], cwd=repo, capture_output=True, text=True, check=False
        )
        if out.returncode == 0:
            found.append((ref, floors(out.stdout)))
    return found


def lowered(current: dict[str, float], earlier: dict[str, float]) -> list[str]:
    """Names of floors that are lower now than before, or were removed."""
    return [k for k, v in earlier.items() if current.get(k, float("-inf")) < v]


def below(name: str, measured: float, current: dict[str, float]) -> str | None:
    floor = current[name]
    if measured < floor:
        return f"{name} {measured:.1f} % is below its floor {floor:.1f} % (ratchets.toml)"
    return None


def missing_shards(shards: list[str]) -> str | None:
    """A problem unless the results are shards 1/N to N/N, each once: a part alone proves no score."""
    counts = {shard.partition("/")[2] for shard in shards}
    if len(counts) != 1:
        return f"mutation results of one run expected, got shards {', '.join(shards) or 'none'}"
    count = int(counts.pop())
    expected = [f"{i}/{count}" for i in range(1, count + 1)]
    if sorted(shards) != sorted(expected):
        return f"mutation results incomplete: got shards {', '.join(shards)} of {count}"
    return None


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    current = floors()
    kind, rest = argv[0], argv[1:]
    if kind == "floors":
        problems = [f"{ref}: {name}" for ref, old in committed_floors() for name in lowered(current, old)]
        for problem in problems:
            print(f"ratchet: floor lowered against {problem}; floors may only go up", file=sys.stderr)
        return 1 if problems else 0
    if kind == "coverage":
        if rest:
            print(f"ratchet: subset run ({' '.join(rest)}): coverage floor not checked")
            return 0
        out = subprocess.run(["coverage", "report", "--format=total"], capture_output=True, text=True, check=True)
        measured = float(out.stdout.strip())
    elif kind == "mutation":
        if not all(arg.isdigit() for arg in rest) or not rest:  # --json files of mutation_score.py
            results = [json.loads(Path(name).read_text(encoding="utf-8")) for name in rest]
            problem = missing_shards([result.get("shard", "1/1") for result in results])
            if problem:
                print(f"ratchet: {problem}", file=sys.stderr)
                return 1
            killed, total = (sum(int(result[key]) for result in results) for key in ("killed", "total"))
        else:
            killed, total = int(rest[0]), int(rest[1])
        measured = 100.0 * killed / total if total else 0.0
    else:
        print(f"ratchet: unknown check {kind!r}", file=sys.stderr)
        return 2
    problem = below(kind, measured, current)
    print(problem or f"ratchet: {kind} {measured:.1f} % >= floor {current[kind]:.1f} %")
    if problem is None and measured >= current[kind] + 1.0:
        print(f"ratchet: {kind} is {measured - current[kind]:.1f} points above its floor; raise it in ratchets.toml")
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
