"""The flow data of TRACE.html, computed from the chain graph; report.py draws it.

- `lineage`: every record with its stage, plain title, state word and the ids it comes from,
  plus the missing ids with their referrers. The page draws one chain or all records from it.
- `flow_columns` and `flow_bands`: questions, decisions, requirements and work packages, each
  split by state, and how many records link one block to the next.
- `filter_keys`: per requirement, every flow block it belongs to, so a selected block filters
  the requirements table.
- `sc_chains`: one chain per success criterion with the first missing link.
- `lead_times` and `histogram`: from the first dated decision a requirement cites to its passing
  evidence.

A requirement's state comes from `trace.req_state` only, so every view counts it the same way.
"""

from __future__ import annotations

import datetime as dt
import re

from .trace import (
    STATES,
    Graph,
    beads_for,
    evidence_state,
    ids_in,
    kind_of,
    known_ids,
    missing_refs,
    missing_targets,
    natural,
    states,
)

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
STAGES = ("Goals and questions", "Decisions", "Requirements", "Work packages")
WORDS = {"done": "done", "progress": "in progress", "waiting": "waiting", "deferred": "deferred", "broken": "broken"}
BINS = ((0, 3), (4, 7), (8, 14), (15, 21), (22, 30), (31, 45), (46, None))


def answered(g: Graph) -> set[str]:
    """Questions some decision answers."""
    return {q for dec in g.decisions.values() for q in ids_in(dec.get("answers", "")) if q in g.questions}


def cited(g: Graph) -> set[str]:
    """Decisions a requirement cites in `source:` or that answer a requirement."""
    by_req = {d for req in g.reqs.values() for d in ids_in(req.get("source", "")) if d in g.decisions}
    return by_req | {d for d, dec in g.decisions.items() if any(r in g.reqs for r in ids_in(dec.get("answers", "")))}


def bead_word(g: Graph, bead: str) -> str:
    """pass, fail or open (every other evidence state) for a work package."""
    ev = evidence_state(g.evidence.get(bead))
    return ev if ev in ("pass", "fail") else "open"


def ups(g: Graph) -> dict[str, list[str]]:
    """Per record, the ids one stage or more up that it comes from, missing ids included.

    A decision comes from the questions it answers; a requirement from its `source:` ids and the
    decisions that answer it; a work package from the requirements in its spec_id. Links within
    one stage (decision `parents:`, requirement `depends-on:`) are left out, because the lineage
    follows records from stage to stage.
    """
    out: dict[str, list[str]] = {sc: [] for sc in g.sc}
    out.update({q: [] for q in g.questions})
    for d, dec in g.decisions.items():
        out[d] = [q for q in dict.fromkeys(ids_in(dec.get("answers", ""))) if kind_of(q) == 0]
    for r, req in g.reqs.items():
        source = [s for s in ids_in(req.get("source", "")) if kind_of(s) < 2]
        answering = [d for d, dec in g.decisions.items() if r in ids_in(dec.get("answers", ""))]
        out[r] = list(dict.fromkeys(source + answering))
    for b, bead in g.beads.items():
        out[b] = [r for r in dict.fromkeys(ids_in(bead.get("spec_id", ""))) if r in g.reqs]
    return out


def lineage(g: Graph) -> dict:
    """Records for the page's lineage views: `[id, stage, title, state, ups]` and the missing ids.

    State words: goal (SC), answered or open (Q), cited or uncited (D, by a requirement), the
    requirement state, and pass, open or fail (work package).
    """
    state, up, ans, cit = states(g), ups(g), answered(g), cited(g)
    records = [[sc, 0, g.goals.get(sc, "success criterion"), "goal", []] for sc in g.sc]
    records += [
        [q, 0, text.split(" — ")[0].strip(), "answered" if q in ans else "open", []] for q, text in g.questions.items()
    ]
    records += [
        [d, 1, dec.get("decision") or dec.get("title", ""), "cited" if d in cit else "uncited", up[d]]
        for d, dec in g.decisions.items()
    ]
    records += [[r, 2, req.get("title", ""), state[r], up[r]] for r, req in g.reqs.items()]
    records += [[b, 3, bead.get("title", ""), bead_word(g, b), up[b]] for b, bead in g.beads.items()]
    return {"records": records, "missing": {t["id"]: t["refs"] for t in missing_targets(g)}}


def flow_columns(g: Graph) -> list[dict]:
    """Four stages, each split into state blocks: `{stage, noun, segs: [{key, word, cls, items}]}`.

    Block keys double as table filters: q-answered, q-open, q-missing, d-cited, d-uncited,
    d-missing, state:<state>, wp-pass, wp-open, wp-fail.
    """
    state, ans, cit = states(g), answered(g), cited(g)
    lost = sorted((t["id"] for t in missing_targets(g)), key=natural)
    beads = sorted(g.beads, key=natural)

    def seg(key: str, word: str, cls: str, items: list[str]) -> dict:
        return {"key": key, "word": word, "cls": cls, "items": items}

    return [
        {
            "stage": "Questions",
            "noun": "questions",
            "segs": [
                seg("q-answered", "answered", "done", [q for q in g.questions if q in ans]),
                seg("q-open", "without a decision", "waiting", [q for q in g.questions if q not in ans]),
                seg("q-missing", "missing", "broken", [m for m in lost if kind_of(m) == 0]),
            ],
        },
        {
            "stage": "Decisions",
            "noun": "decisions",
            "segs": [
                seg("d-cited", "cited by a requirement", "done", [d for d in g.decisions if d in cit]),
                seg("d-uncited", "no requirement cites it", "waiting", [d for d in g.decisions if d not in cit]),
                seg("d-missing", "missing", "broken", [m for m in lost if kind_of(m) == 1]),
            ],
        },
        {
            "stage": "Requirements",
            "noun": "requirements",
            "segs": [seg(f"state:{s}", WORDS[s], s, [r for r in g.reqs if state[r] == s]) for s in STATES],
        },
        {
            "stage": "Work packages",
            "noun": "work packages",
            "segs": [
                seg(f"wp-{ev}", word, cls, [b for b in beads if bead_word(g, b) == ev])
                for ev, word, cls in (
                    ("pass", "passing", "done"),
                    ("open", "open", "progress"),
                    ("fail", "failing", "broken"),
                )
            ],
        },
    ]


def flow_bands(g: Graph, columns: list[dict]) -> list[dict]:
    """Links between blocks of adjacent stages: `{a, b, src, dst}`.

    `src` counts the records of block a that some record of block b comes from; `dst` counts the
    records of block b that come from block a. Pairs without a link are left out.
    """
    up = ups(g)
    bands = []
    for left, right in zip(columns, columns[1:], strict=False):
        for a in left["segs"]:
            here = set(a["items"])
            for b in right["segs"]:
                src: set[str] = set()
                dst = 0
                for ident in b["items"]:
                    hit = here.intersection(up.get(ident, []))
                    src |= hit
                    dst += bool(hit)
                if dst:
                    bands.append({"a": a["key"], "b": b["key"], "src": len(src), "dst": dst})
    return bands


def filter_keys(g: Graph) -> dict[str, list[str]]:
    """Per requirement, the flow blocks it belongs to, in stage order.

    q-answered / q-missing: it comes from an answered / a missing question, directly or through a
    decision it cites. d-cited / d-missing: it cites a decision that exists / does not exist.
    state:<state>, then wp-<pass|open|fail> for each kind of work package it has.
    """
    state, up, ans = states(g), ups(g), answered(g)
    out = {}
    for r in g.reqs:
        decisions = [d for d in up[r] if kind_of(d) == 1]
        questions = [q for q in up[r] if q.startswith("Q-")] + [q for d in decisions for q in up.get(d, [])]
        keys = []
        if any(q in ans for q in questions):
            keys.append("q-answered")
        if any(q.startswith("Q-") and q not in g.questions for q in questions):
            keys.append("q-missing")
        if any(d in g.decisions for d in decisions):
            keys.append("d-cited")
        if any(d not in g.decisions for d in decisions):
            keys.append("d-missing")
        keys.append(f"state:{state[r]}")
        words = {bead_word(g, b) for b in beads_for(g, r)}
        keys += [f"wp-{ev}" for ev in ("pass", "open", "fail") if ev in words]
        out[r] = keys
    return out


def sc_chains(g: Graph) -> list[dict]:
    """Per success criterion: five steps (ids, done, broken), the first missing step and its title.

    Questions: those the requirements cite or that their decisions answer, all present and
    answered. Decisions: those the requirements cite or that answer those questions, all present.
    Requirements: those naming the criterion, none with a missing link. Work packages: there are
    requirements, and every one has a work package or is deferred. Evidence: every work package
    passes. A step is broken when it holds a missing id, a requirement with a missing link or a
    failing work package.
    """
    state, up, ans = states(g), ups(g), answered(g)
    known, every = set(g.questions) | set(g.decisions), known_ids(g)
    chains = []
    for sc in g.sc:
        reqs = sorted((r for r, req in g.reqs.items() if sc in ids_in(req.get("source", ""))), key=natural)
        decisions = {d for r in reqs for d in up[r] if kind_of(d) == 1}
        questions = {q for r in reqs for q in up[r] if q.startswith("Q-")} | {
            q for d in decisions for q in up.get(d, [])
        }
        decisions |= {d for d, dec in g.decisions.items() if set(ids_in(dec.get("answers", ""))) & questions}
        beads = sorted({b for r in reqs for b in beads_for(g, r)}, key=natural)
        words = {b: bead_word(g, b) for b in beads}
        passing = [b for b in beads if words[b] == "pass"]
        steps = [
            ("Questions", sorted(questions, key=natural), all(q in ans for q in questions), questions - known),
            ("Decisions", sorted(decisions, key=natural), decisions <= known, decisions - known),
            ("Requirements", reqs, bool(reqs) and all(state[r] != "broken" for r in reqs), set()),
            (
                "Work packages",
                beads,
                bool(reqs) and all(beads_for(g, r) or state[r] == "deferred" for r in reqs),
                set(),
            ),
            ("Evidence", passing, bool(beads) and len(passing) == len(beads), set()),
        ]
        broken = [
            bool(steps[0][3]),
            bool(steps[1][3]),
            any(missing_refs(g, r, every) for r in reqs),
            False,
            "fail" in words.values(),
        ]
        first = next((i for i, step in enumerate(steps) if not step[2]), None)
        chains.append(
            {
                "sc": sc,
                "title": g.goals.get(sc, ""),
                "steps": [{"stage": n, "ids": ids, "done": done} for n, ids, done, _lost in steps],
                "first_missing": first,
                "broken": first is not None and broken[first],
            }
        )
    return chains


def stage_tiles(g: Graph) -> list[tuple[str, int, int, str]]:
    """(stage, done, total, what done means) for the four stage tiles."""
    with_bead = [r for r in g.reqs if beads_for(g, r)]
    passing = [b for b in g.beads if bead_word(g, b) == "pass"]
    return [
        ("Goals and questions", len(answered(g)), len(g.questions), "questions answered"),
        ("Decisions", len(cited(g)), len(g.decisions), "cited by a requirement"),
        ("Requirements", len(with_bead), len(g.reqs), "have a work package"),
        ("Work packages", len(passing), len(g.beads), "evidence passing"),
    ]


def _date(text: str) -> dt.date | None:
    found = DATE.search(text or "")
    return dt.date.fromisoformat(found.group(0)) if found else None


def lead_times(g: Graph, today: str) -> list[dict]:
    """Lead time per requirement with a dated decision: start, end (done only) and days.

    Start is the earliest date in the title of a decision the requirement comes from; end is the
    latest `after.at` of its passing work packages. Open work counts to `today`. Requirements
    without a dated decision are left out.

    Args:
        g (Graph): the chain graph.
        today (str): the report date, `YYYY-MM-DD` or an ISO time.

    Returns:
        list[dict]: `{req, title, state, start, end, days}` in requirement order.
    """
    state, up = states(g), ups(g)
    now = _date(today) or dt.date.today()
    rows = []
    for r, req in g.reqs.items():
        starts = [d for d in (_date(g.decisions[x].get("title", "")) for x in up[r] if x in g.decisions) if d]
        if not starts:
            continue
        start = min(starts)
        end = None
        if state[r] == "done":
            ends = [_date(str(g.evidence[b]["after"].get("at", ""))) for b in beads_for(g, r)]
            end = max((e for e in ends if e), default=None)
            if end is None:
                continue
        days = ((end or now) - start).days
        rows.append(
            {
                "req": r,
                "title": req.get("title", ""),
                "state": state[r],
                "start": start.isoformat(),
                "end": end.isoformat() if end else None,
                "days": max(days, 0),
            }
        )
    return rows


def histogram(days: list[int]) -> list[int]:
    """How many lead times fall into each of BINS (0-3, 4-7, 8-14, 15-21, 22-30, 31-45, 46+ days)."""
    return [sum(1 for d in days if lo <= d and (hi is None or d <= hi)) for lo, hi in BINS]


def flow_data(g: Graph) -> dict:
    """Everything report.py needs from the flow side, in one dict."""
    columns = flow_columns(g)
    return {
        "chains": sc_chains(g),
        "stages": stage_tiles(g),
        "columns": columns,
        "bands": flow_bands(g, columns),
        "keys": filter_keys(g),
        "lineage": lineage(g),
    }
