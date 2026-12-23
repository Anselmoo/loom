"""POC — not production code, may be deleted.

Writes <root>/reports/TRACE.html from the trace data, inside the shared page frame.

`frame` wraps a page in the shared frame of assets/page-frame.html (header and footer art,
top bar with the page switch and the colour-mode toggle, meta line, footer line). METRICS and
TRACE both use it. PAGES lists the page switch as (key, label, file in the same reports folder);
HERO is the cropped, aria-hidden Selvedge hero a framed page places below its headline. TRACE's
own CSS, markup and script live in assets/report-template.html (the TRACE reference is
assets/design/trace-reference.html).

Python writes every view of TRACE as HTML: the "N things need you" line and the Needs-you
cards, the segmented state bar (or the strip for 60 requirements or fewer) with the counts and
their deltas, the stage tiles, one chain per goal, the flow between stages, the lead times and
the requirements table with a mini graph per row. The page script only filters the table,
shows tooltips and draws the lineage views when asked. The page loads nothing from the network.

The counts of each report are stored beside it in `.trace-counts.json` (generated time, the
count per state and the keys of every Needs-you item), so the next report can show the change
since this one and mark new items.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from .common import now

if TYPE_CHECKING:
    from .trace import Graph

ASSETS = Path(__file__).resolve().parents[2] / "assets"
TEMPLATE = ASSETS / "report-template.html"
FRAME = ASSETS / "page-frame.html"
PAGES = (("trace", "Trace", "TRACE.html"), ("metrics", "Metrics", "METRICS.html"))
FRAME_SLOT = re.compile(r"<!--([A-Z][A-Z0-9_]*)-->|/\*([A-Z][A-Z0-9_]*)\*/")
HERO = (
    '<svg class="hero" viewBox="0 112 1200 128" preserveAspectRatio="xMidYMid slice" aria-hidden="true" '
    'focusable="false"><use href="#loom-hero" width="1200" height="352"/></svg>'
)


def inline_assets(template: str) -> str:
    """loom.css and the Selvedge sprite."""
    art = (ASSETS / "loom-art.svg").read_text(encoding="utf-8")
    text = template.replace("/*LOOM_CSS*/", (ASSETS / "loom.css").read_text(encoding="utf-8"))
    text = text.replace("<!--LOOM_ART-->", art)
    return text


def page_nav(current: str) -> str:
    """The "Trace · Metrics" switch: a link per page, the current one a span with aria-current.

    Args:
        current (str): the key of the page being written, one of the keys in PAGES.

    Returns:
        str: the inner HTML of the frame's `nav.pages`.

    Raises:
        ValueError: when `current` names no page in PAGES.
    """
    if current not in {key for key, _label, _file in PAGES}:
        raise ValueError(f"no page {current!r} in the page switch")
    items = [
        f'<span aria-current="page">{label}</span>' if key == current else f'<a href="{file}">{label}</a>'
        for key, label, file in PAGES
    ]
    return '<span aria-hidden="true">·</span>'.join(items)


def frame(
    *,
    page: str,
    repo: str,
    root: str,
    cmd: str,
    sources: str,
    title: str,
    h1: str,
    generated: str,
    main: str,
    lead: str = "",
    css: str = "",
    script: str = "",
    defs: str = "",
    after: str = "",
) -> str:
    """One generated page inside the shared frame of assets/page-frame.html.

    The frame holds the shared CSS block (tokens equal to assets/loom.css), the Selvedge header
    and footer (aria-hidden), the top bar with the repo name, the page switch and the one
    colour-mode toggle, the H1, the meta line, the footer line, the mouse-only tooltip box, the
    live region, `say()` with the copy handler and the theme script. Every slot is filled in one
    pass, so text a page brings in is never read as a slot. Plain-text arguments are escaped here;
    `main`, `lead`, `css`, `script`, `defs` and `after` go in as they are.

    Args:
        page (str): the key of this page in PAGES, marked aria-current in the switch.
        repo (str): the repository name for the brand and the meta line.
        root (str): the loom root relative to the repository, without a trailing slash.
        cmd (str): the loom.py command that wrote the page, e.g. "metrics --html".
        sources (str): what the page was read from, for the footer line.
        title (str): the document title.
        h1 (str): the page heading.
        generated (str): the time the page was written.
        main (str): the page's HTML inside <main>, after the meta line.
        lead (str): HTML between the H1 and the meta line, e.g. a one-line count.
        css (str): the page's own CSS, after the shared block.
        script (str): the page's own script, run after the frame script.
        defs (str): hidden SVG defs placed once at the top of <body>.
        after (str): HTML placed after the footer art, e.g. a tooltip box.

    Returns:
        str: the whole HTML document.

    Raises:
        RuntimeError: when the frame file lacks one of the slots.
    """
    esc = html.escape
    slots = {
        "FRAME_TITLE": esc(title),
        "PAGE_CSS": css,
        "LOOM_ART": (ASSETS / "loom-art.svg").read_text(encoding="utf-8"),
        "PAGE_DEFS": defs,
        "FRAME_REPO": esc(repo),
        "FRAME_NAV": page_nav(page),
        "FRAME_H1": esc(h1),
        "PAGE_LEAD": lead,
        "FRAME_META": f"{esc(repo)} · <code>{esc(root)}/</code> · generated {esc(generated)} by "
        f"<code>loom.py {esc(cmd)}</code>",
        "PAGE_MAIN": main,
        "FRAME_FOOTER": f"Written by loom.py {esc(cmd)} from {esc(sources)}. No model, no network.",
        "PAGE_AFTER": after,
        "PAGE_SCRIPT": script,
    }
    template = FRAME.read_text(encoding="utf-8")
    missing = [name for name in slots if f"<!--{name}-->" not in template and f"/*{name}*/" not in template]
    if missing:
        raise RuntimeError(f"{FRAME} has no slot for {', '.join(missing)}")
    return FRAME_SLOT.sub(lambda m: slots.get(m.group(1) or m.group(2), m.group(0)), template)


COUNTS_FILE = ".trace-counts.json"
TRACE_SOURCES = "field lines, work packages and evidence records"
STRIP_MAX = 60
SHOWN_REFS = 5
SHOWN_ROWS = 3
OPEN_FIRST = 15
SLOWEST = 10
STATES = ("done", "progress", "waiting", "deferred", "broken")
WEIGHT = ("broken", "progress", "waiting", "deferred", "done")
WORD = {"done": "done", "progress": "in progress", "waiting": "waiting", "deferred": "deferred", "broken": "broken"}
FILL = {
    "done": "var(--take)",
    "progress": "var(--keep)",
    "waiting": "var(--open)",
    "deferred": "var(--later)",
    "broken": "var(--risk-h)",
}
EV = {
    "pass": ("take", "passing", "var(--take)"),
    "open": ("keep", "open", "var(--keep)"),
    "fail": ("err", "failing", "var(--risk-h)"),
}
OTHER = {
    "goal": "goal",
    "answered": "answered",
    "open": "without a decision",
    "cited": "cited",
    "uncited": "no requirement cites it",
}
NOUNS = (
    ("goal or question", "goals and questions"),
    ("decision", "decisions"),
    ("requirement", "requirements"),
    ("work package", "work packages"),
)
TYPES = {"Q": "question", "D": "decision", "REQ": "requirement", "SC": "success criterion"}
LABELS = {
    "q-answered": "Requirements that come from an answered question",
    "q-missing": "Requirements that come from a missing question",
    "d-cited": "Requirements that cite a decision",
    "d-missing": "Requirements that cite a missing decision",
    **{f"state:{s}": f"Requirements {WORD[s]}" for s in STATES},
    "wp-pass": "Requirements with a passing work package",
    "wp-open": "Requirements with an open work package",
    "wp-fail": "Requirements with a failing work package",
}
# Loose ends that are not errors: (one, many, what to do, command). Shown folded under "Also open, not urgent".
QUIET = {
    "sc-without-req": (
        "success criterion without a requirement",
        "success criteria without a requirement",
        "Name each in a requirement's source.",
        "/loom:work-packages",
    ),
    "decision-uncited": (
        "decision nobody cites",
        "decisions nobody cites",
        "Cite each in a requirement, or drop it.",
        "/loom:loom-decide",
    ),
    "decision-superseded": (
        "link to a replaced decision",
        "links to a replaced decision",
        "Cite the decision in force, or name it in `superseded by:`.",
        "/loom:loom-decide",
    ),
    "question-unanswered": (
        "question without a decision",
        "questions without a decision",
        "Decide them in one round.",
        "/loom:loom-decide",
    ),
    "bead-without-req": (
        "work package without a requirement",
        "work packages without a requirement",
        "Link each to a requirement with --spec-id.",
        "/loom:loom-trace",
    ),
    "bead-order-vs-depends-on": (
        "work package out of order",
        "work packages out of order",
        "Add the dependency its requirement names.",
        "/loom:loom-trace",
    ),
    "duplicate-bead-id": (
        "work package id stored twice",
        "work package ids stored twice",
        "Keep one line per id.",
        "/loom:loom-trace",
    ),
    "pm-without-change": (
        "post-mortem without a change",
        "post-mortems without a change",
        "Name the gate, test or STANDARD line.",
        "/loom:loom-status",
    ),
    "research-missing": (
        "research file missing or without a Basis",
        "research files missing or without a Basis",
        "Write the file with one `## Basis`, or fix the `research:` path.",
        "/loom:loom-decide",
    ),
    "data-unpinned": (
        "data line without a sha256",
        "data lines without a sha256",
        "Pin each `data:` line with `sha256:<64 hex>`.",
        "/loom:loom-decide",
    ),
    "friction-without-bead": (
        "friction entry without a work package",
        "friction entries without a work package",
        "Triage each into a work package.",
        "/loom:loom-status",
    ),
}


def _esc(text: object) -> str:
    """Text made safe for HTML content and attribute values."""
    return html.escape(str(text))


def _count(n: int, one: str, many: str = "") -> str:
    """`1 record`, `2 records`, `1,250 records`; `many` when the plural is not `one + s`."""
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def _sign(n: int) -> str:
    """+2, −2 (a minus sign, not a hyphen), 0."""
    return f"+{n}" if n > 0 else f"−{-n}" if n < 0 else "0"


def _natural(ident: str) -> list:
    """Sort key that orders the numbers inside an id by value: tally-2 before tally-10."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", ident)]


def stamp(at: str) -> str:
    """`2026-12-14T09:12:00Z` as `2026-12-14 09:12`."""
    return at[:16].replace("T", " ")


def need_keys(data: dict) -> list[str]:
    """One key per Needs-you item: `<missing id>|<referrer>` per broken link, `fail|<bead>` per failing record,
    `review|<decision>` per decision changed after confirmation, `research|<decision>` per decision on unmeasured
    research."""
    keys = {f"{e['target']}|{e['id']}" for e in data["loose_ends"] if e["kind"] == "dangling" and "target" in e}
    keys |= {
        f"fail|{e['id']}"
        for e in data["loose_ends"]
        if e["kind"] == "evidence-not-passing" and e.get("state") == "failed"
    }
    keys |= {f"review|{d}" for d in review_decisions(data)}
    keys |= {f"research|{d}" for d in unmeasured_decisions(data)}
    return sorted(keys)


def counts_record(data: dict, generated: str) -> dict:
    """What `.trace-counts.json` stores for the next report: the time, the count per state, the Needs-you keys."""
    return {"generated": generated, "states": dict(data["states"]), "needs": need_keys(data)}


def read_counts(path: Path) -> dict | None:
    """The previous report's counts, or None when the file is missing, unreadable or of another shape."""
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or not isinstance(stored.get("generated"), str):
        return None
    states, needs = stored.get("states"), stored.get("needs", [])
    if not isinstance(states, dict) or not all(isinstance(v, int) for v in states.values()):
        return None
    if not isinstance(needs, list) or not all(isinstance(k, str) for k in needs):
        return None
    return stored


class Index:
    """Records by id from the lineage data: stage, title, state key and the ids each comes from."""

    def __init__(self, lineage: dict) -> None:
        self.rec = {r[0]: (r[1], r[2], r[3], r[4]) for r in lineage["records"]}
        self.missing: dict[str, list[str]] = lineage["missing"]

    def title(self, ident: str) -> str:
        """The record's plain title, or what kind of record a missing id would be."""
        if ident in self.rec:
            return self.rec[ident][1]
        return f"missing: no {TYPES.get(ident.split('-')[0], 'record')} has this id"

    def word(self, ident: str) -> str:
        """The record's state word, as `state_word` gives it."""
        return state_word(self.rec, ident)

    def tip(self, ident: str) -> str:
        """The tooltip of a chip or pill: id, plain title and state word."""
        return f"{ident} · {self.title(ident)} · {self.word(ident)}"

    def chip(self, ident: str, *, first: bool = False) -> str:
        """An id chip: opens the chain under Lineage. One chip per group carries the tab stop."""
        rec = self.rec.get(ident)
        if rec is None:
            cls, label = "err", f"{ident} · missing"
        elif rec[0] == 3:
            cls, label = EV[rec[2]][0], f"{ident} · {EV[rec[2]][1]}"
        else:
            cls, label = "", ident
        return (
            f'<button type="button" class="chip {cls}" data-id="{_esc(ident)}" tabindex="{0 if first else -1}" '
            f'data-tip="{_esc(self.tip(ident))}" aria-describedby="chip-hint">{_esc(label)}</button>'
        )

    def chips(self, ids: list[str], first: bool = False) -> str:
        """Chips for the ids in order; with `first`, the first chip carries the group's tab stop."""
        return "".join(self.chip(i, first=first and k == 0) for k, i in enumerate(ids))


def state_word(rec: dict, ident: str) -> str:
    """The plain state word of a record: a requirement state, passing/open/failing, or answered, cited, missing."""
    if ident not in rec:
        return "missing"
    kind, _title, state = rec[ident][:3]
    if kind == 2:
        return str(WORD.get(state, state))
    if kind == 3:
        return str(EV.get(state, EV["open"])[1])
    return str(OTHER.get(state, state))


def copy_cmd(cmd: str) -> str:
    """The copy pattern: the command in mono and a Copy button beside it (the frame handles the click)."""
    c = _esc(cmd)
    return (
        f'<span class="act"><code class="cmd">{c}</code><button type="button" class="btn" data-copy="{c}" '
        f'aria-label="Copy {c}">Copy</button></span>'
    )


def failing_beads(data: dict) -> list[str]:
    """Work packages whose evidence record fails its after state, in natural id order."""
    ends = [e for e in data["loose_ends"] if e["kind"] == "evidence-not-passing" and e.get("state") == "failed"]
    return sorted({e["id"] for e in ends}, key=_natural)


def review_decisions(data: dict) -> list[str]:
    """Decisions whose text changed after the owner confirmed them; a claim refuses them until confirmed again."""
    return sorted({e["id"] for e in data["loose_ends"] if e["kind"] == "decision-review-open"}, key=_natural)


def unmeasured_decisions(data: dict) -> list[str]:
    """Decisions whose research has no measured result; a claim refuses work that rests on them."""
    return sorted({e["id"] for e in data["loose_ends"] if e["kind"] == "research-unmeasured"}, key=_natural)


def review_row(
    ix: Index, decision: str, new: bool, since: str, said: str = "changed after the owner confirmed it"
) -> str:
    """One decision to settle: its chip, its plain text and the command to settle it."""
    title = ix.rec[decision][1] if decision in ix.rec else ""
    text = f"<b>{_esc(decision)}</b> {said}" + (f": {_esc(title)}" if title else "")
    return (
        f'<li class="row"><div class="what"><div>{text}{_new_mark(int(new), since)}</div>'
        f'<div class="refs" data-rove>{ix.chip(decision, first=True)}</div></div>{copy_cmd("/loom:loom-decide")}</li>'
    )


def _new_mark(n: int, date: str) -> str:
    """The "new since <date>" mark, with the count when more than one item is new; empty for none."""
    return f'<span class="new">{f"{n} " if n > 1 else ""}new since {_esc(date)}</span>' if n else ""


def _ref_kinds(refs: list[str], kind_of: dict[str, int]) -> str:
    """How many referrers of each stage, requirements first: "35 requirements, 26 decisions"."""
    parts = []
    for k in (2, 1, 3, 0):
        n = sum(1 for r in refs if kind_of.get(r, 0) == k)
        if n:
            parts.append(_count(n, NOUNS[k][0], NOUNS[k][1]))
    return ", ".join(parts)


def fold_rows(rows: list[str], ul_id: str, more: str) -> str:
    """The first SHOWN_ROWS rows, the rest under one "Show n more …" fold."""
    shown, rest = rows[:SHOWN_ROWS], rows[SHOWN_ROWS:]
    out = f'<ul class="rows" id="{ul_id}">{"".join(shown)}</ul>'
    if rest:
        out += (
            f'<details class="more"><summary>Show {len(rest)} more {more}</summary>'
            f'<ul class="rows">{"".join(rest)}</ul></details>'
        )
    return out


def target_row(ix: Index, target: str, refs: list[str], new: int, since: str) -> str:
    """One missing id: what it is, how many records point to it, five of them, the rest folded, the command."""
    kinds = {r: ix.rec[r][0] if r in ix.rec else 0 for r in refs}
    kind = TYPES.get(target.split("-")[0], "record")
    head, more = refs[:SHOWN_REFS], refs[SHOWN_REFS:]
    text = (
        f"<b>{_esc(target)}</b> is a {kind} that does not exist, referenced by {_count(len(refs), 'record')} "
        f"({_ref_kinds(refs, kinds)}){_new_mark(new, since)}"
    )
    group = (
        f'<div class="refs" data-rove>{ix.chip(target, first=True)} <span class="mut small">referenced by</span> '
        f"{ix.chips(head)}" + (f'<span class="mut small">and {len(more)} more</span>' if more else "") + "</div>"
    )
    fold = (
        f'<details class="more"><summary>Show the other {len(more)} for {_esc(target)}</summary>'
        f"<div data-rove>{ix.chips(more, first=True)}</div></details>"
        if more
        else ""
    )
    cmd = "/loom:work-packages" if target.startswith("REQ-") else "/loom:loom-decide"
    return f'<li class="row"><div class="what"><div>{text}</div>{group}{fold}</div>{copy_cmd(cmd)}</li>'


def failing_row(ix: Index, bead: str, new: bool, since: str) -> str:
    """One failing evidence record: its work package, its requirement and the close command."""
    rec = ix.rec.get(bead)
    title = rec[1] if rec else bead
    req = [u for u in (rec[3] if rec else []) if u.startswith("REQ-")]
    refs = f"{ix.chip(bead, first=True)}" + (f' <span class="mut small">for</span> {ix.chip(req[0])}' if req else "")
    return (
        f'<li class="row"><div class="what"><div><b>{_esc(title)}</b>: the acceptance command fails'
        f'{_new_mark(int(new), since)}</div><div class="refs" data-rove>{refs}</div></div>'
        f"{copy_cmd('/loom:loom-close ' + bead)}</li>"
    )


def needs_html(ix: Index, data: dict, previous: dict | None) -> tuple[str, str]:
    """The "N things need you" line and the Needs-you cards: broken links by missing id, failing evidence,
    decisions changed after confirmation, then everything else folded under "Also open, not urgent".

    Returns:
        tuple[str, str]: the inner HTML of the needs line and of the cards.
    """
    targets = list(ix.missing.items())
    failing = failing_beads(data)
    reviews = review_decisions(data)
    research = unmeasured_decisions(data)
    before = set(previous["needs"]) if previous else None
    since = previous["generated"][:10] if previous else ""

    def fresh(key: str) -> bool:
        return before is not None and key not in before

    ref_total = sum(len(refs) for _t, refs in targets)
    parts = []
    if targets:
        parts.append(f"{_count(len(targets), 'missing record')} ({_count(ref_total, 'reference')})")
    if failing:
        parts.append(_count(len(failing), "failing evidence", "failing evidence records"))
    if reviews:
        parts.append(
            _count(len(reviews), "decision changed after confirmation", "decisions changed after confirmation")
        )
    if research:
        parts.append(_count(len(research), "decision on unmeasured research", "decisions on unmeasured research"))
    n = len(targets) + len(failing) + len(reviews) + len(research)
    line = (
        f"<b>{_count(n, 'thing needs', 'things need')} you:</b> {', '.join(parts)}."
        if n
        else "Nothing needs you right now."
    )
    cards = ""
    if targets:
        rows = [target_row(ix, t, refs, sum(fresh(f"{t}|{r}") for r in refs), since) for t, refs in targets]
        cards += (
            f'<section class="need" aria-labelledby="g-missing"><div class="need-head"><span class="n" '
            f'aria-hidden="true">'
            f'{len(targets)}</span><div><h3 id="g-missing">{_count(len(targets), "missing record")}</h3><p>'
            f"{_count(ref_total, 'reference points', 'references point')} to {'an id' if len(targets) == 1 else 'ids'} "
            "that no record defines. Write the record, or point the references to one that exists.</p></div></div>"
            f"{fold_rows(rows, 'rows-missing', 'missing records')}</section>"
        )
    if failing:
        rows = [failing_row(ix, b, fresh(f"fail|{b}"), since) for b in failing]
        cards += (
            f'<section class="need" aria-labelledby="g-fail"><div class="need-head"><span class="n" aria-hidden="true">'
            f'{len(failing)}</span><div><h3 id="g-fail">'
            f"{_count(len(failing), 'failing evidence', 'failing evidence records')}</h3><p>A work package whose "
            "acceptance command no longer passes. Rerun close after the fix.</p></div></div>"
            f"{fold_rows(rows, 'rows-failing', 'failing evidence records')}</section>"
        )
    if reviews:
        rows = [review_row(ix, d, fresh(f"review|{d}"), since) for d in reviews]
        said = _count(len(reviews), "decision changed after confirmation", "decisions changed after confirmation")
        cards += (
            '<section class="need" aria-labelledby="g-review"><div class="need-head">'
            f'<span class="n" aria-hidden="true">{len(reviews)}</span><div><h3 id="g-review">{said}</h3>'
            "<p>A claim refuses work that rests on these decisions until the owner confirms the new text.</p>"
            "</div></div>"
            f"{fold_rows(rows, 'rows-review', 'decisions changed after confirmation')}</section>"
        )
    if research:
        rows = [
            review_row(ix, d, fresh(f"research|{d}"), since, "rests on research with no measured result")
            for d in research
        ]
        said = _count(len(research), "decision on unmeasured research", "decisions on unmeasured research")
        cards += (
            '<section class="need" aria-labelledby="g-research"><div class="need-head">'
            f'<span class="n" aria-hidden="true">{len(research)}</span><div><h3 id="g-research">{said}</h3>'
            "<p>A claim refuses work that rests on these decisions until their research has a measured result. "
            "Run the research skill, then decide again.</p></div></div>"
            f"{fold_rows(rows, 'rows-research', 'decisions on unmeasured research')}</section>"
        )
    cards += quiet_html(data)
    return line, cards


def quiet_html(data: dict) -> str:
    """Waiting requirements and every loose end that is not an error, folded in one line with their commands."""
    waiting = data["states"].get("waiting", 0)
    quiet = []
    if waiting:
        quiet.append(
            (
                _count(waiting, "requirement waits", "requirements wait") + " for a work package",
                "This is expected before work-packages runs.",
                "/loom:work-packages",
            )
        )
    for kind, (one, many, hint, cmd) in QUIET.items():
        n = len({e["id"] for e in data["loose_ends"] if e["kind"] == kind})
        if n:
            quiet.append((f"{n:,} {one if n == 1 else many}", hint, cmd))
    if not quiet:
        return ""
    return (
        f'<details class="need quiet"><summary>Also open, not urgent: {" · ".join(q[0] for q in quiet)}</summary><ul>'
        + "".join(f"<li>{text}. {hint} {copy_cmd(cmd)}</li>" for text, hint, cmd in quiet)
        + "</ul></details>"
    )


def overview_html(rows: list[dict], counts: dict[str, int], previous: dict | None) -> str:
    """The segmented bar (more than 60 requirements) or the strip, the five state counts and the change since."""
    total = sum(counts.values())
    before = previous["states"] if previous else None
    since = previous["generated"][:10] if previous else ""

    def delta(k: str) -> int:
        return counts[k] - before.get(k, 0) if before is not None else 0

    words = ", ".join(f"{counts[k]} {WORD[k]}" for k in STATES)
    sentence = f"{_count(total, 'requirement')}: {words}."
    if not total:
        top = '<p class="mut">No requirements yet.</p>'
    elif total > STRIP_MAX:
        spans = []
        for k in STATES:
            if counts[k]:
                tip = f"{WORD[k]}: {counts[k]} of {total} requirements"
                tip += f", {_sign(delta(k))} since {since}" if before is not None else ""
                tip += f". Pick “{WORD[k]}” below to list them."
                label = f"<em>{WORD[k]} {counts[k]}</em>" if counts[k] / total > 0.12 else ""
                spans.append(
                    f'<span class="s-{k}" data-state="{k}" style="--n:{counts[k]}" aria-hidden="true" '
                    f'data-tip="{_esc(tip)}">{label}</span>'
                )
        top = f'<div class="segbar" role="img" aria-label="{_esc(sentence)}">{"".join(spans)}</div>'
    else:
        tiles = []
        for k, row in enumerate(sorted(rows, key=lambda r: _natural(r["req"]))):
            s, rid = row["state"], _esc(row["req"])
            said = f"{row['req']}: {row['title']}, {WORD[s]}"
            tiles.append(
                f'<a href="#r-{rid}" class="s-{s}" data-id="{rid}" data-strip tabindex="{0 if k == 0 else -1}" '
                f'aria-label="{_esc(said)}" data-tip="{_esc(said.replace(": ", " · ", 1).replace(", ", " · "))}"></a>'
            )
        top = (
            '<nav class="strip" aria-label="Requirements, one tile each. Arrow keys move, Enter jumps to the row." '
            f"data-rove>{''.join(tiles)}</nav>"
        )
    buttons = "".join(
        f'<button type="button" class="cnt" data-state="{k}" aria-pressed="false"><i class="s-{k}" aria-hidden="true">'
        f"</i>{WORD[k]} <b>{counts[k]}</b>"
        + (f'<span class="delta">{_sign(delta(k))}</span>' if delta(k) else "")
        + "</button>"
        for k in STATES
    )
    if before is None:
        change = "First report: the next one shows what changed since this one."
    else:
        moved = [
            f"{_sign(delta(k))} {WORD[k]}" for k in ("broken", "done", "progress", "waiting", "deferred") if delta(k)
        ]
        change = f"Since the last report on {_esc(since)}: {', '.join(moved) or 'no change'}."
    return (
        top + f'<div class="counts" role="group" aria-label="Show these requirements in the table" '
        f'aria-describedby="since">{buttons}</div>'
        + f'<p class="since" id="since">{change} Pick a state to list its requirements in the table below.</p>'
    )


def stages_html(stages: list) -> str:
    """The four stage tiles: "n of m" in words and a bar, or "none yet" when the stage is empty."""
    out = []
    for name, done, total, said in stages:
        body = (
            f'<span>{done} of {total} {_esc(said)}</span><div class="bar" aria-hidden="true">'
            f'<i style="width:{round(100 * done / total)}%"></i></div>'
            if total
            else "<span>none yet</span>"
        )
        out.append(f'<div class="stage"><b>{_esc(name)}</b>{body}</div>')
    return "".join(out)


def chains_html(chains: list[dict]) -> str:
    """One row per success criterion: five steps, a check on each done step, the first missing link marked."""
    if not chains:
        return '<p class="mut">No success criteria in the brief yet.</p>'
    out = []
    width = 880
    dx = (width - 120) / 4
    for c in chains:
        first, broken, steps = c["first_missing"], c["broken"], c["steps"]
        g = ""
        for i, step in enumerate(steps):
            x, ids, done, here = 60 + i * dx, step["ids"], step["done"], i == first
            col = "var(--take)" if done else "var(--risk-h)" if here and broken else "var(--open)"
            if i < len(steps) - 1:
                solid = done and (first is None or i < first)
                stroke = 'style="stroke:var(--take)"' if solid else 'style="stroke:var(--line)" stroke-dasharray="4 5"'
                g += f'<line x1="{x + 14:g}" y1="34" x2="{x + dx - 14:g}" y2="34" stroke-width="3" {stroke}/>'
            listed = f"{len(ids)} ({', '.join(ids[:5])}{', …' if len(ids) > 5 else ''})" if ids else "none"
            said = "done" if done else ("broken here" if broken else "next step here") if here else "waiting"
            g += (
                f'<circle data-pick="{_esc(ids[0]) if ids else ""}" '
                f'data-tip="{_esc(f"{c['sc']} · {step['stage']}: {listed} · {said}")}" cx="{x:g}" cy="34" '
                f'r="{13 if here else 10}" style="fill:{col}{";stroke:var(--ink);stroke-width:2.5" if here else ""}"/>'
            )
            if done:
                g += f'<path d="M{x - 4:g},34l3,3l6,-6" style="stroke:var(--on-fill)" stroke-width="2" fill="none"/>'
            sample = ", ".join(ids[:2]) + (f" +{len(ids) - 2}" if len(ids) > 2 else "")
            g += (
                f'<text x="{x:g}" y="66" text-anchor="middle" font-weight="700">{step["stage"]}</text>'
                f'<text class="sub" x="{x:g}" y="84" text-anchor="middle">{_esc(sample or "—")}</text>'
            )
            if here:
                ink, mark = ("var(--risk-h)", "broken here") if broken else ("var(--mut)", "next step here")
                g += f'<text x="{x:g}" y="11" text-anchor="middle" class="sub" style="fill:{ink}">{mark}</text>'
        state = "complete" if first is None else f"{'broken at' if broken else 'next step:'} {steps[first]['stage']}"
        label = f"{c['sc']}, {c['title']}: {state}" if c["title"] else f"{c['sc']}: {state}"
        out.append(
            f'<div class="chain"><div class="sc"><b>{_esc(c["sc"])}</b><span>{_esc(c["title"])}</span></div>'
            f'<svg viewBox="0 0 {width} 92" role="img" aria-label="{_esc(label)}">{g}</svg></div>'
        )
    return "".join(out)


def flow_html(
    columns: list[dict], bands: list[dict], counts: dict[str, int], rows: list[dict], keys: dict[str, list[str]]
) -> tuple[str, str]:
    """The flow figure (four columns split by state, bands between them) and the select's options.

    Block heights follow the record count; a band's height at each end is its share of the block.
    Blocks that filter the table carry `data-flow`; every block and band carries its counts as a tooltip.
    Each option of the select says how many requirements its filter lists. The caption counts the
    requirements a missing id breaks apart from those broken by failing evidence.

    Args:
        columns (list[dict]): `flow.flow_columns`.
        bands (list[dict]): `flow.flow_bands`.
        counts (dict[str, int]): requirements per state.
        rows (list[dict]): the matrix rows, each with its `missing` ids.
        keys (dict[str, list[str]]): `flow.filter_keys`, the blocks each requirement belongs to.

    Returns:
        tuple[str, str]: the figure (or a "no records" line) and the options of the select.
    """
    filters = [s for col in columns for s in col["segs"] if s["key"] in LABELS and s["items"]]
    listed = {s["key"]: sum(1 for k in keys.values() if s["key"] in k) for s in filters}
    pick = '<option value="">Rows not done (default)</option>' + "".join(
        f'<option value="{_esc(s["key"])}">{_esc(col["stage"])}: {_esc(s["word"])} → '
        f"{_count(listed[s['key']], 'requirement')}</option>"
        for col in columns
        for s in col["segs"]
        if s["key"] in LABELS and s["items"]
    )
    totals = [sum(len(s["items"]) for s in col["segs"]) for col in columns]
    if not any(totals) or not filters:
        return '<p class="mut">No records to show yet.</p>', pick
    width, height, top, col_w, gap = 960, 340, 34, 14, 6
    col_x = (130, 390, 650, 900)
    unit = (height - top - 12 - gap * 4) / max(totals)
    box: dict[str, dict] = {}
    g = ""
    for ci, col in enumerate(columns):
        y = top
        last = ci == len(columns) - 1
        g += (
            f'<text x="{col_x[ci] + (col_w if last else col_w / 2):g}" y="16" '
            f'text-anchor="{"end" if last else "middle"}" '
            f'font-weight="700">{col["stage"]} <tspan class="sub" font-weight="400">{totals[ci]}</tspan></text>'
        )
        for s in col["segs"]:
            if not s["items"]:
                continue
            h = max(3.0, len(s["items"]) * unit)
            box[s["key"]] = {
                "x": col_x[ci],
                "y": y,
                "h": h,
                "out": y,
                "in": y,
                "seg": s,
                "col": col,
                "total": totals[ci],
            }
            y += h + gap
    sum_out: dict[str, int] = {}
    sum_in: dict[str, int] = {}
    for b in bands:
        sum_out[b["a"]] = sum_out.get(b["a"], 0) + b["src"]
        sum_in[b["b"]] = sum_in.get(b["b"], 0) + b["dst"]
    paths = ""
    for band in bands:
        a, b = box.get(band["a"]), box.get(band["b"])
        if not a or not b:
            continue
        sa, sb = a["seg"], b["seg"]
        hs = max(1.0, a["h"] * band["src"] / max(sum_out[band["a"]], len(sa["items"])))
        hd = max(1.0, b["h"] * band["dst"] / max(sum_in[band["b"]], len(sb["items"])))
        x1, x2 = a["x"] + col_w, b["x"]
        mx = (x1 + x2) / 2
        tip = (
            f"{band['src']} of {len(sa['items'])} {a['col']['noun']} ({sa['word']}) → "
            f"{band['dst']} of {len(sb['items'])} {b['col']['noun']} ({sb['word']})"
        )
        paths += (
            f'<path class="band" d="M{x1:g},{a["out"]:.1f}C{mx:g},{a["out"]:.1f} {mx:g},{b["in"]:.1f} '
            f"{x2:g},{b['in']:.1f}"
            f"L{x2:g},{b['in'] + hd:.1f}C{mx:g},{b['in'] + hd:.1f} {mx:g},{a['out'] + hs:.1f} "
            f'{x1:g},{a["out"] + hs:.1f}Z" '
            f'style="fill:{FILL[sb["cls"]]}" data-tip="{_esc(tip)}"/>'
        )
        a["out"] += hs
        b["in"] += hd
    for key, b in box.items():
        s, n = b["seg"], len(b["seg"]["items"])
        link = key in LABELS
        tip = f"{b['col']['stage']} · {s['word']}: {n} of {b['total']}" + (
            ". Select to list the requirements in the table." if link else ""
        )
        g += (
            f'<rect class="seg{"" if link else " nolink"}" data-flow="{_esc(key) if link else ""}" x="{b["x"]:g}" '
            f'y="{b["y"]:.1f}" width="{col_w}" height="{b["h"]:.1f}" rx="2" '
            f'style="fill:{FILL[s["cls"]]};stroke:var(--mut)" '
            f'stroke-width=".6" data-tip="{_esc(tip)}"/>'
        )
        if b["h"] >= 11 or s["cls"] == "broken":
            g += (
                f'<text class="lab" x="{b["x"] - 6:g}" y="{b["y"] + min(b["h"] / 2 + 4, 14):.1f}" text-anchor="end">'
                f"{_esc(s['word'])} {n}</text>"
            )
    seg = {s["key"]: s["items"] for col in columns for s in col["segs"]}
    by_missing = sum(1 for r in rows if r.get("missing"))
    other = counts.get("broken", 0) - by_missing
    broken = ""
    if by_missing:
        broken = f" {_count(by_missing, 'requirement points', 'requirements point')} to a missing id"
        broken += f"; {other} more {'is' if other == 1 else 'are'} broken by failing evidence." if other else "."
    elif other:
        broken = f" {_count(other, 'requirement is', 'requirements are')} broken by failing evidence."
    caption = (
        f"{len(seg.get('d-cited', []))} of {totals[1]} decisions are cited by a requirement; "
        f"{counts.get('done', 0)} of {totals[2]} requirements are done; {len(seg.get('wp-pass', []))} of {totals[3]} "
        f"work packages pass.{broken} The table below lists any block you pick."
    )
    figure = (
        f'<figure><svg id="sankey" role="img" aria-labelledby="sankey-cap" viewBox="0 0 {width} '
        f'{height}">{paths}{g}</svg>'
        f'<figcaption id="sankey-cap">{_esc(caption)}</figcaption></figure>'
    )
    return figure, pick


def _lt_row(row: dict, max_days: int, note: str, *, fold: bool = False) -> str:
    """One lead-time row: title and id, a bar scaled to the longest lead time, days and state; hidden when folded."""
    days = row["days"]
    if row["end"]:
        tip = f"{row['req']}: first decision {row['start']}, passing {row['end']}, {days} days"
    else:
        tip = f"{row['req']}: first decision {row['start']}, still {note} today, {days} days later"
    width = max(3, round(100 * days / max_days)) if max_days else 3
    return (
        f'<li{" hidden data-fold" if fold else ""} data-tip="{_esc(tip)}"><div><b>{_esc(row["title"])}</b> '
        f'<code>{_esc(row["req"])}</code></div><div class="bar" aria-hidden="true" style="width:{width}%"></div>'
        f"<div>{days} days · {_esc(note)}</div></li>"
    )


def lead_html(lead: list[dict], undated: int) -> dict[str, str]:
    """The open list (oldest first, the rest folded after 15), its toggle, the histogram and the slowest ten."""
    from .flow import BINS, histogram

    open_rows = sorted(
        (r for r in lead if r["state"] not in ("done", "deferred")), key=lambda r: (-r["days"], _natural(r["req"]))
    )
    done = sorted((r for r in lead if r["state"] == "done"), key=lambda r: (-r["days"], _natural(r["req"])))
    longest = max([r["days"] for r in open_rows[:1] + done[:1]], default=0)
    items = "".join(_lt_row(r, longest, WORD[r["state"]], fold=i >= OPEN_FIRST) for i, r in enumerate(open_rows))
    if not open_rows:
        items = '<li class="mut">No open requirement has a dated decision.</li>'
    more = ""
    if len(open_rows) > OPEN_FIRST:
        more = (
            f'<button type="button" class="btn" id="open-more" aria-expanded="false" '
            f'data-all="Show all {len(open_rows)} open" data-less="Show the oldest {OPEN_FIRST} only">'
            f"Show all {len(open_rows)} open</button>"
        )
    if undated:
        said = _count(undated, "requirement has", "requirements have")
        more += f'<p class="mut small">{said} no dated decision and no lead time.</p>'
    slow = "".join(_lt_row(r, longest, "done") for r in done[:SLOWEST]) or '<li class="mut">None yet.</li>'
    if not done:
        return {
            "OPEN": items,
            "OPEN_MORE": more,
            "HIST": '<p class="mut">No requirement is done yet.</p>',
            "SLOW": slow,
        }
    days = [r["days"] for r in done]
    hist = histogram(days)
    width, height = 460, 170
    bw, peak = (width - 20) / len(BINS), max(hist)
    g = ""
    for i, ((lo, hi), n) in enumerate(zip(BINS, hist, strict=True)):
        h = round((height - 50) * n / peak)
        x = 10 + i * bw
        span = f"{lo} days or more" if hi is None else f"{lo} to {hi} days"
        tick = f"{lo}+" if hi is None else f"{lo}–{hi}"
        g += (
            f'<rect x="{x + 4:g}" y="{height - 30 - h}" width="{bw - 8:g}" height="{max(h, 1)}" rx="3" '
            f'style="fill:{"var(--risk-m)" if lo > 21 else "var(--take)"}" '
            f'data-tip="{_count(n, "done requirement")} took '
            f'{span}"/>'
            f'<text x="{x + bw / 2:g}" y="{height - 34 - h}" text-anchor="middle">{n}</text>'
            f'<text class="sub" x="{x + bw / 2:g}" y="{height - 12}" text-anchor="middle">{tick} d</text>'
        )
    ordered = sorted(days)
    slow_n = sum(1 for d in days if d > 21)
    caption = (
        f"Lead time of the {_count(len(done), 'done requirement')}: median {ordered[len(ordered) // 2]} days; "
        f"{slow_n} took longer than 21 days (amber bars). The slowest ten are listed below."
    )
    figure = (
        f'<figure id="hist-fig"><svg id="hist" role="img" aria-labelledby="hist-cap" viewBox="0 0 {width} {height}">'
        f'{g}</svg><figcaption id="hist-cap">{_esc(caption)}</figcaption></figure>'
    )
    return {"OPEN": items, "OPEN_MORE": more, "HIST": figure, "SLOW": slow}


def shown_sources(ups: list[str], known: set[str] | dict, limit: int = 3) -> list[str]:
    """Up to `limit` sources: missing ids first, then the others, each group in its own order."""
    missing = [u for u in ups if u not in known]
    return (missing + [u for u in ups if u in known])[:limit]


def mini_edges(ups: list[str], beads: list[str], known: set[str] | dict) -> list[tuple[str, str | None, str]]:
    """The edges of a row's mini graph, at most three sources and three work packages.

    Missing ids take the three source places first, so a break hides behind "+n more" only when
    there are more than three, and the overflow label then counts the hidden missing ones.

    Returns:
        list[tuple[str, str | None, str]]: `(source, "REQ", linked|missing)` per source, then
        `("REQ", bead, "linked")` per work package, or `("REQ", None, "expected")` when there is none.
    """
    edges: list[tuple[str, str | None, str]] = [
        (u, "REQ", "linked" if u in known else "missing") for u in shown_sources(ups, known)
    ]
    if beads:
        return edges + [("REQ", b, "linked") for b in beads[:3]]
    return [*edges, ("REQ", None, "expected")]


def mini_svg(req: str, ups: list[str], beads: list[str], deferred: bool, rec: dict) -> str:
    """The handbook mini graph of one requirement: sources, the requirement, its work packages.

    Solid = linked, dashed red = a missing id (a real break), dashed grey = expected, not there yet.
    Pill strokes come from `pl-*` classes, not inline styles, so the hover highlight can recolour them.
    """
    left, right = shown_sources(ups, rec), beads[:3]
    rows = max(len(left), len(right), 1) + (1 if len(ups) > 3 or len(beads) > 3 else 0)
    height = 6 + rows * 20
    cy, pw, cx, rx = height / 2, 80, 112, 222

    def title(i: str) -> str:
        return rec[i][1] if i in rec else "missing"

    def pill(i: str, x: float, y: float, fill: str, stroke: str, ink: str, dash: bool) -> str:
        """One pill: `stroke` names its `pl-*` class (line, miss, take, keep, err, ink)."""
        tip = f"{i} · {title(i)} · {state_word(rec, i)}"
        label = i if len(i) <= 11 else i[:10] + "…"
        dashed = ' stroke-dasharray="3 2"' if dash else ""
        return (
            f'<g class="pill" data-id="{_esc(i)}" data-tip="{_esc(tip)}"><rect x="{x:g}" y="{y - 8:g}" width="{pw}" '
            f'height="16" rx="8" class="pl-{stroke}" style="fill:{fill}"{dashed}/>'
            f'<text x="{x + pw / 2:g}" y="{y + 3.5:g}" text-anchor="middle" style="fill:{ink}">{_esc(label)}</text></g>'
        )

    def ys(n: int) -> list[float]:
        return [16 + i * 20 for i in range(n)]

    g = ""
    for (u, _req, kind), y in zip(mini_edges(left, [], rec)[: len(left)], ys(len(left)), strict=True):
        miss = kind == "missing"
        g += (
            f'<path d="M{pw + 2},{y:g}C{pw + 20},{y:g} {cx - 20},{cy:g} {cx},{cy:g}" fill="none" '
            f'style="stroke:{"var(--risk-h)" if miss else "var(--mut)"}" stroke-width="{1.6 if miss else 1.2}"'
            f"{' stroke-dasharray="4 3"' if miss else ''}/>"
            + pill(
                u,
                2,
                y,
                "var(--card)",
                "miss" if miss else "line",
                "var(--risk-h)" if miss else "var(--ink)",
                miss,
            )
        )
    if right:
        for b, y in zip(right, ys(len(right)), strict=True):
            cls, _word, fill = EV.get(rec[b][2] if b in rec else "open", EV["open"])
            g += (
                f'<path d="M{cx + pw},{cy:g}C{cx + pw + 20},{cy:g} {rx - 20},{y:g} {rx},{y:g}" fill="none" '
                f'style="stroke:var(--mut)" stroke-width="1.2"/>' + pill(b, rx, y, fill, cls, "var(--on-fill)", False)
            )
    else:
        g += (
            f'<path d="M{cx + pw},{cy:g}H{rx}" fill="none" style="stroke:var(--mut)" stroke-dasharray="3 3"/><g>'
            f'<rect x="{rx}" y="{cy - 8:g}" width="{pw}" height="16" rx="8" class="pl-mut" '
            f'style="fill:var(--card)" stroke-dasharray="3 2"/>'
            f'<text x="{rx + pw / 2:g}" y="{cy + 3.5:g}" text-anchor="middle" class="sub">'
            f"{'deferred' if deferred else 'none yet'}</text></g>"
        )
    if len(ups) > 3:
        hidden = [u for u in ups if u not in left]
        lost = sum(1 for u in hidden if u not in rec)
        said_more = f"+{len(hidden)} more" + (f", {lost} missing" if lost else "")
        g += f'<text class="sub" x="4" y="{height - 4}">{said_more}</text>'
    if len(beads) > 3:
        g += f'<text class="sub" x="{rx + 2}" y="{height - 4}">+{len(beads) - 3} more</text>'
    g += pill(req, cx, cy, "var(--ink)", "ink", "var(--bg)", False)
    came = ", ".join(u if u in rec else f"{u} (missing)" for u in ups) or "nothing"
    goes = (
        f"work packages {', '.join(f'{b} ({state_word(rec, b)})' for b in beads)}." if beads else "no work package yet."
    )
    said = _esc(f"{req} comes from {came}; {goes}")
    return f'<svg class="mini" viewBox="0 0 304 {height:g}" role="img" aria-label="{said}">{g}</svg>'


def matrix_html(ix: Index, rows: list[dict], keys: dict[str, list[str]]) -> tuple[str, str]:
    """Table rows, rows not done first (broken first), done rows hidden; and the caption.

    Each row carries `data-state` and `data-keys` (its flow blocks) for the page script's filter.
    The first chip of the first shown row is the table's one tab stop.
    """
    ordered = sorted(rows, key=lambda r: (WEIGHT.index(r["state"]), _natural(r["req"])))
    out, stop = [], True
    for row in ordered:
        rid, state, hidden = row["req"], row["state"], row["state"] == "done"
        ups = list(dict.fromkeys(ix.rec[rid][3] + row.get("missing", []))) if rid in ix.rec else row.get("missing", [])
        first = stop and not hidden
        stop = stop and not first
        wps = (
            ix.chips(row["beads"]) or f'<span class="chip none">{"deferred" if row["deferred"] else "none yet"}</span>'
        )
        out.append(
            f'<tr id="r-{_esc(rid)}" data-state="{state}" data-keys="{" ".join(keys.get(rid, [f"state:{state}"]))}"'
            f"{' hidden' if hidden else ''}><th "
            f'scope="row"><b>{_esc(row["title"])}</b><br>{ix.chip(rid, first=first)}</th>'
            f'<td><span class="st"><i class="s-{state}" aria-hidden="true"></i>{WORD[state]}</span></td>'
            f'<td class="links">{mini_svg(rid, ups, row["beads"], row["deferred"], ix.rec)}</td>'
            f'<td>{ix.chips(ups)}</td><td class="wp">{wps}</td></tr>'
        )
    shown = sum(1 for r in rows if r["state"] != "done")
    if rows:
        out.append('<tr id="mx-none" hidden><td colspan="5" class="mut">No requirement matches.</td></tr>')
    else:
        out.append('<tr id="mx-none"><td colspan="5" class="mut">No requirements yet.</td></tr>')
    return "".join(out), f"Requirements not done yet: {shown} of {len(rows)}."


def friction_html(entries: list[dict]) -> str:
    """Friction log rows: date and F-id, step, what was observed, the fix and the work package."""
    if not entries:
        return '<tr><td colspan="5" class="mut">No friction entries.</td></tr>'
    return "".join(
        f'<tr><th scope="row">{_esc(e["date"] or "—")}<br><code class="mut">{_esc(e["id"])}</code></th>'
        f"<td>{_esc(e['step'])}</td><td>{_esc(e['observed'])}</td><td>{_esc(e['fix'])}</td>"
        f"<td><code>{_esc(e['bead'] or '—')}</code></td></tr>"
        for e in entries
    )


def trace_flow(g: Graph, today: str) -> dict:
    """The flow data of the page plus the lead times up to `today` (the report time)."""
    from .flow import flow_data, lead_times

    return dict(flow_data(g), lead=lead_times(g, today))


def focus_of(ix: Index, data: dict) -> str | None:
    """The record the lineage opens at: the first referrer of the first missing id, else the first failing
    work package, else the first requirement not done, else the first record."""
    for _target, refs in ix.missing.items():
        return refs[0]
    failing = failing_beads(data)
    if failing:
        return failing[0]
    rows = sorted(data["matrix"], key=lambda r: (WEIGHT.index(r["state"]), _natural(r["req"])))
    if rows:
        return rows[0]["req"]
    return next(iter(ix.rec), None)


def _template_parts() -> tuple[str, str, str]:
    """The page's CSS, main markup and script from assets/report-template.html."""
    text = TEMPLATE.read_text(encoding="utf-8")
    css = re.search(r"<style>\n?(.*?)</style>", text, re.S)
    script = re.search(r"<script>\n?(.*?)</script>\s*$", text, re.S)
    if not css or not script:
        raise RuntimeError(f"{TEMPLATE} needs one <style> block and a closing <script> block")
    return css.group(1), text[css.end() : script.start()].strip("\n"), script.group(1)


def render_trace(repo: str, root: str, data: dict, previous: dict | None, generated: str) -> str:
    """TRACE.html for the trace data (`as_dict` plus `flow` from `trace_flow`), in the shared page frame.

    Args:
        repo (str): the repository name.
        root (str): the loom root relative to the repository.
        data (dict): `trace.as_dict(g)` with `flow` set to `trace_flow(g, generated)`.
        previous (dict | None): the previous report's `.trace-counts.json`, or None on a first report.
        generated (str): the report time, an ISO time.

    Returns:
        str: the whole HTML document.
    """
    fl = data["flow"]
    ix = Index(fl["lineage"])
    line, cards = needs_html(ix, data, previous)
    figure, pick = flow_html(fl["columns"], fl["bands"], data["states"], data["matrix"], fl["keys"])
    rows, caption = matrix_html(ix, data["matrix"], fl["keys"])
    dated = {r["req"] for r in fl["lead"]}
    undated = sum(1 for r in data["matrix"] if r["req"] not in dated and r["state"] not in ("done", "deferred"))
    island = {
        "records": fl["lineage"]["records"],
        "missing": {t: [_kind(t), refs] for t, refs in ix.missing.items()},
        "focus": focus_of(ix, data),
        "labels": LABELS,
    }
    slots = {
        "NEEDS": cards,
        "HERO": HERO,
        "OVERVIEW": overview_html(data["matrix"], data["states"], previous),
        "STAGES": stages_html(fl["stages"]),
        "CHAINS": chains_html(fl["chains"]),
        "FLOW_PICK": pick,
        "FLOW": figure,
        **lead_html(fl["lead"], undated),
        "MX_CAP": caption,
        "MX_ROWS": rows,
        "FRICTION": friction_html(data.get("friction", [])),
        "DATA": json.dumps(island, ensure_ascii=False).replace("</", "<\\/"),
    }
    css, main, script = _template_parts()
    main = FRAME_SLOT.sub(lambda m: slots.get(m.group(1) or "", m.group(0)), main)
    return frame(
        page="trace",
        repo=repo,
        root=root,
        cmd="trace --html",
        sources=TRACE_SOURCES,
        title="loom trace",
        h1="Where the chain stands",
        generated=stamp(generated),
        main=main,
        lead=f'  <p class="lead" id="needline">{line}</p>',
        css=css,
        script=script,
        after='<span class="sr-only" id="chip-hint">Opens its chain under Lineage.</span>',
    )


def _kind(ident: str) -> int:
    from .trace import kind_of

    return kind_of(ident)


def write_trace_html(repo: Path, root: Path, data: dict) -> Path:
    """Write <root>/reports/TRACE.html and, beside it, the counts the next report compares with.

    The previous `.trace-counts.json` is read before it is replaced, so this report shows the change
    since the last one. `data` is `trace.as_dict(g)` with `flow` set to `trace_flow(g, now())`.
    """
    out = root / "reports" / "TRACE.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    counts = out.parent / COUNTS_FILE
    previous = read_counts(counts)
    generated = now()
    try:
        rel = root.relative_to(repo).as_posix()
    except ValueError:
        rel = root.name
    out.write_text(render_trace(repo.name, rel, data, previous, generated), encoding="utf-8")
    counts.write_text(json.dumps(counts_record(data, generated), indent=1) + "\n", encoding="utf-8")
    return out
