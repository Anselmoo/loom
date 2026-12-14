"""A synthetic tally project for TRACE.html, written as loom records on disk.

`write_tally(root, scale)` writes the Brief, decisions, requirements, a bead export and evidence
records for the tally story (a word-count CLI gaining `--json`). Every value is arithmetic on the
index, so the same scale writes the same files each time. One scale unit is 7 questions,
14 decisions and 21 requirements (three per area), so scale 1 draws the strip (21 requirements)
and scale 10 the segmented bar (210).

Requirements fall into states by index: every 17th is deferred, a third of the rest have no bead
yet, a sixth have an open bead, the others pass. `targets` missing ids are referenced: the first
by every 9th requirement, the second by every 7th decision, and so on. `failing` beads carry an
after state that fails.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

AREAS = ("OUT", "CNT", "ERR", "CLI", "ENC", "PERF", "DOC")
GOALS = (
    ("SC-1", "tally --json prints the counts"),
    ("SC-2", "plain output stays the same"),
    ("SC-3", "errors name the file and exit 2"),
    ("SC-4", "counts are right for every line ending"),
    ("SC-5", "large files count in seconds"),
    ("SC-6", "help text explains every flag"),
)
AREA_GOAL = {"OUT": "SC-1", "CNT": "SC-4", "ERR": "SC-3", "CLI": "SC-6", "ENC": "SC-4", "PERF": "SC-5", "DOC": "SC-6"}
TITLES = {
    "OUT": (
        "a single file prints as one JSON object",
        "several files print as one JSON list",
        "JSON keys keep a fixed order",
    ),
    "CNT": ("a last line without newline is counted", "CRLF line endings count once", "empty input counts as zero"),
    "ERR": ("an unreadable file exits 2 with a message", "a missing file is named", "errors go to stderr"),
    "CLI": ("--help lists every flag", "unknown flags exit 2", "-w prints words only"),
    "ENC": ("UTF-8 input counts characters right", "a byte order mark is not a word", "NUL bytes are counted"),
    "PERF": ("a 1 GB file counts in under 10 s", "memory stays flat on large input", "stdin streams"),
    "DOC": ("the README shows --json output", "every flag has a help line", "exit codes are documented"),
}
DAY0 = dt.date(2026, 10, 1)
TODAY = "2026-12-14T09:12:00Z"


def day(n: int) -> str:
    """The ISO date n days after 2026-10-01."""
    return (DAY0 + dt.timedelta(days=n)).isoformat()


def missing_ids(scale: int, targets: int) -> list[str]:
    """Ids that no record defines: questions and decisions numbered past the last real one."""
    out = []
    for i in range(targets):
        out.append(f"Q-{7 * scale + 50 + i}" if i % 2 == 0 else f"D-{14 * scale + 300 + i:03d}")
    return out


def write_tally(root: Path, scale: int = 1, *, targets: int = 2, failing: int = 1) -> dict:
    """Write the tally records under `root` (the loom root) and return what was planted.

    Args:
        root (Path): the loom root, e.g. `<repo>/loom`; created when missing.
        scale (int): how many units of 7 questions, 14 decisions and 21 requirements.
        targets (int): how many missing ids the records point to.
        failing (int): how many passing beads get a failing after state instead.

    Returns:
        dict: `missing` (target -> referrer ids), `failing` (bead ids), `deferred` and `waiting`
        (requirement ids), and the counts of each record type.
    """
    for sub in ("requirements", "decisions", "work", "evidence"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    n_q, n_d = 7 * scale, 14 * scale
    questions = [f"Q-{i:02d}" for i in range(1, n_q + 1)]
    decisions = [f"D-{i:03d}" for i in range(1, n_d + 1)]
    lost = missing_ids(scale, targets)
    lost_q = [t for t in lost if t.startswith("Q-")]
    lost_d = [t for t in lost if t.startswith("D-")]
    planted: dict = {"missing": {t: [] for t in lost}, "failing": [], "deferred": [], "waiting": []}

    brief = ["# BRIEF", *(f"- {sc}: {text} — tested by: `true`" for sc, text in GOALS)]
    brief += [f"- {q}: Which rule holds for case {i + 1}? — default: yes" for i, q in enumerate(questions)]
    (root / "BRIEF.md").write_text("\n".join(brief) + "\n", encoding="utf-8")

    for i, d in enumerate(decisions):
        answers = [questions[i // 2]] if i % 2 == 0 and (i // 2) % 5 != 4 else []
        if lost_q and i % 7 == 3:
            target = lost_q[(i // 7) % len(lost_q)]
            answers.append(target)
            planted["missing"][target].append(d)
        text = f"## {d} — {day(i * 66 // n_d)}\n- decision: count {TITLES[AREAS[i % 7]][i % 3]}\n"
        text += f"- answers: {', '.join(answers) or '—'}\n- door: two-way\n- mode: confirmed (tally)\n"
        (root / "decisions" / f"{d}.md").write_text(text, encoding="utf-8")

    beads, bead_no, n_fail = [], 0, 0
    blocks: dict[str, list[str]] = {a: [] for a in AREAS}
    for n in range(21 * scale):
        area, k = AREAS[n % 7], n // 7
        req = f"REQ-{area}-{k + 1:02d}"
        source = [AREA_GOAL[area], decisions[(n * 2) % n_d]]
        if n % 5 == 1:
            source.append(decisions[(n * 2 + 3) % n_d])
        if lost_d and n % 9 == 4:
            target = lost_d[(n // 9) % len(lost_d)]
            source.append(target)
            planted["missing"][target].append(req)
        title = TITLES[area][k % 3] + ("" if k < 3 else f" (case {k + 1})")
        deferred = n % 17 == 16
        release = "deferred" if deferred else "0.1"
        blocks[area].append(
            f"### {req} — {title}\n- statement: {title}\n- source: {', '.join(source)}\n"
            f"- acceptance: [1] (`tally --json tests/{n}.txt`)\n- depends-on: —\n- release: {release}\n"
        )
        if deferred:
            planted["deferred"].append(req)
            continue
        plan = "waiting" if n % 3 == 2 else "open" if n % 6 == 1 else "pass"
        if plan == "waiting":
            planted["waiting"].append(req)
            continue
        for extra in range(1 + (n % 8 == 0 and plan == "pass")):
            bead_no += 1
            bead = f"tally-{bead_no}"
            beads.append({"id": bead, "title": title, "issue_type": "feature", "spec_id": req, "status": "open"})
            start = (n * 2) % n_d * 66 // n_d
            record: dict = {"bead": bead, "title": title}
            if plan == "pass":
                fail = n_fail < failing and area == "ENC"
                n_fail += fail
                if fail:
                    planted["failing"].append(bead)
                end = day(min(73, start + 2 + (n * 5 + extra) % 30))
                record["after"] = {"exit": 1 if fail else 0, "neighbour_exit": 0, "at": f"{end}T10:00:00Z"}
            (root / "evidence" / bead).mkdir(parents=True, exist_ok=True)
            (root / "evidence" / bead / "record.toml").write_text(_toml(record), encoding="utf-8")
    for area, text in blocks.items():
        (root / "requirements" / f"{area.lower()}.md").write_text("\n".join(text), encoding="utf-8")
    (root / "work" / "beads.jsonl").write_text("\n".join(json.dumps(b) for b in beads) + "\n", encoding="utf-8")
    planted.update(questions=n_q, decisions=n_d, requirements=21 * scale, beads=bead_no)
    return planted


def _toml(record: dict) -> str:
    """A record.toml with the top-level strings and an optional [after] table."""
    lines = [f'{k} = "{v}"' for k, v in record.items() if isinstance(v, str)]
    if "after" in record:
        lines.append("\n[after]")
        lines += [f"{k} = {json.dumps(v)}" for k, v in record["after"].items()]
    return "\n".join(lines) + "\n"
