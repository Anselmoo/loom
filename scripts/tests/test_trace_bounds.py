"""TRACE.html: clicks, captions and every threshold of the page, tested on both sides.

Thresholds: the strip up to 60 requirements, three Needs-you rows, five referrers, fifteen open
lead times, the slowest ten, a bar label above 12 % of the bar, amber lead times above 21 days,
a flow label from 11 px, an id of up to 11 characters in a pill, three sources and three work
packages in a mini graph, and in the page script 7 records per stage, a 28-character title and
a label for every sixth record.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from conftest import SCRIPT
from tally_trace import TODAY, write_tally

from loomlib import flow, report, trace

TEMPLATE = (SCRIPT.parent.parent / "assets" / "report-template.html").read_text()
SCRIPT_JS = TEMPLATE.split("<script>")[-1]
CSS = TEMPLATE[TEMPLATE.index("<style>") : TEMPLATE.index("</style>")]
EMPTY = report.Index({"records": [], "missing": {}})


def scaled(repo: Path, scale: int, **kw: int) -> tuple[str, dict]:
    shutil.rmtree(repo / "loom")
    write_tally(repo / "loom", scale, **kw)
    g = trace.build(repo, repo / "loom")
    data = dict(trace.as_dict(g), flow=report.trace_flow(g, TODAY))
    return report.render_trace(repo.name, "loom", data, None, TODAY), data


def test_bar_segments_carry_their_state_and_the_click_filters_the_table(repo: Path) -> None:
    html, data = scaled(repo, 4)
    segs = re.findall(r'<span class="s-(\w+)" data-state="(\w+)" style="--n:\d+"', html)
    assert segs and all(a == b for a, b in segs)
    assert (
        "const bar = e.target.closest('.segbar [data-state]');\n"
        "  if (bar) { setMxFilter('state:' + bar.dataset.state, {toggle: true, scroll: true}); return; }"
    ) in SCRIPT_JS


def test_chain_dots_name_their_first_record_and_the_click_opens_it_in_one_record_view(repo: Path) -> None:
    html, data = scaled(repo, 2)
    chains = flow.sc_chains(trace.build(repo, repo / "loom"))
    picks = re.findall(r'<circle data-pick="([^"]*)"', html)
    expected = [s["ids"][0] if s["ids"] else "" for c in chains for s in c["steps"]]
    assert picks == expected
    branch = re.search(r"const dot = e\.target\.closest\('\.chain \[data-pick\]'\);(.*?)return; \}", SCRIPT_JS, re.S)
    assert (
        branch
        and "setView('one')" in branch.group(1)
        and "setChain(dot.dataset.pick, {scroll: true})" in branch.group(1)
    )


def test_flow_caption_counts_only_requirements_a_missing_id_breaks(repo: Path) -> None:
    html, data = scaled(repo, 17, targets=8, failing=5)
    by_missing = sum(1 for r in data["matrix"] if r["missing"])
    other = data["states"]["broken"] - by_missing
    cap = re.search(r'<figcaption id="sankey-cap">(.*?)</figcaption>', html)
    assert cap and f"{by_missing} requirements point to a missing id" in cap.group(1)
    assert f"{other} more are broken by failing evidence" in cap.group(1)
    assert by_missing == len([1 for k in data["flow"]["keys"].values() if "d-missing" in k])


def test_flow_select_says_how_many_requirements_each_choice_lists(repo: Path) -> None:
    html, data = scaled(repo, 3)
    keys = data["flow"]["keys"]
    select = re.search(r'<select id="flow-pick">(.*?)</select>', html, re.S)
    assert select
    options = dict(re.findall(r'<option value="([^"]+)">([^<]*)</option>', select.group(1)))
    assert options
    for key, text in options.items():
        n = sum(1 for k in keys.values() if key in k)
        assert text.endswith(f"→ {n} requirement{'s' if n != 1 else ''}"), text
    assert options["q-answered"].startswith("Questions: answered → ")


def test_mini_graph_draws_missing_ids_first_and_counts_hidden_missing_ones() -> None:
    ups = ["SC-1", "D-901", "D-902", "D-903", "D-904"]
    svg = report.mini_svg("REQ-OUT-01", ups, [], False, {"SC-1": (0, "goal", "goal", [])})
    pills = re.findall(r'class="pill" data-id="([^"]+)"', svg)
    assert pills[:3] == ["D-901", "D-902", "D-903"]
    assert ">+2 more, 1 missing</text>" in svg
    assert [e[0] for e in report.mini_edges(ups, [], {"SC-1"})][:3] == ["D-901", "D-902", "D-903"]


@pytest.mark.parametrize(
    ("ups", "said"),
    [(["A-1", "A-2", "A-3", "A-4"], "+1 more"), (["A-1", "D-6", "D-7", "D-8", "D-9"], "+2 more, 1 missing")],
)
def test_mini_graph_overflow_names_hidden_missing_ids_only_when_there_are_some(ups: list, said: str) -> None:
    rec = {i: (0, "t", "goal", []) for i in ("A-1", "A-2", "A-3", "A-4")}
    svg = report.mini_svg("REQ-OUT-01", ups, [], False, rec)
    assert f">{said}</text>" in svg


def test_highlight_stroke_is_not_overridden_by_inline_styles() -> None:
    rec = {"SC-1": (0, "t", "goal", []), "tally-1": (3, "t", "pass", [])}
    svg = report.mini_svg("REQ-OUT-01", ["SC-1", "D-284"], ["tally-1"], False, rec)
    for rect in re.findall(r"<rect [^>]*>", svg):
        style = re.search(r'style="([^"]*)"', rect)
        assert not style or "stroke" not in style.group(1), rect
        assert re.search(r'class="pl-\w+"', rect), rect
    assert CSS.index(".mini rect.pl-") < CSS.index(".mini .hl rect")
    assert CSS.index("#lin-svg circle.n-") < CSS.index("#lin-svg .node.hl circle")
    assert (
        'style="fill:${colorOf(x)};stroke:' not in SCRIPT_JS and 'style="fill:${colorOf(id)};stroke:' not in SCRIPT_JS
    )


def test_histogram_tooltip_is_singular_for_one_requirement() -> None:
    row = {"req": "REQ-OUT-01", "title": "t", "state": "done", "start": "2026-10-01", "end": "2026-10-03", "days": 2}
    hist = report.lead_html([row], 0)["HIST"]
    assert 'data-tip="1 done requirement took 0 to 3 days"' in hist
    assert 'data-tip="0 done requirements took 4 to 7 days"' in hist


def rows(n: int, state: str = "done") -> list[dict]:
    return [{"req": f"REQ-OUT-{i:02d}", "title": "t", "state": state} for i in range(1, n + 1)]


@pytest.mark.parametrize(("n", "strip"), [(60, True), (61, False)])
def test_strip_up_to_sixty_requirements(n: int, strip: bool) -> None:
    html = report.overview_html(rows(n), {**dict.fromkeys(report.STATES, 0), "done": n}, None)
    assert ('<nav class="strip"' in html) is strip and ('class="segbar"' in html) is not strip


@pytest.mark.parametrize(("n", "labelled"), [(12, False), (13, True)])
def test_bar_label_only_above_twelve_percent(n: int, labelled: bool) -> None:
    counts = {**dict.fromkeys(report.STATES, 0), "done": 100 - n, "broken": n}
    html = report.overview_html(rows(100), counts, None)
    assert (f"<em>broken {n}</em>" in html) is labelled


@pytest.mark.parametrize(("n", "fold"), [(3, False), (4, True)])
def test_three_rows_per_needs_card(n: int, fold: bool) -> None:
    html = report.fold_rows(["<li>x</li>"] * n, "rows-x", "things")
    assert html.count("<li>x</li>") == n and ("<summary>Show 1 more things</summary>" in html) is fold


@pytest.mark.parametrize(("n", "more"), [(5, False), (6, True)])
def test_five_referrers_then_a_fold(n: int, more: bool) -> None:
    refs = [f"REQ-OUT-{i:02d}" for i in range(1, n + 1)]
    html = report.target_row(EMPTY, "D-284", refs, 0, "")
    assert ("and 1 more" in html) is more and ("Show the other 1 for D-284" in html) is more
    assert html.split('<div class="refs"')[1].split("</div>")[0].count("data-id=") == 1 + 5


def lead(n: int, state: str, days: int = 5) -> list[dict]:
    end = "2026-10-10" if state == "done" else None
    return [
        {"req": f"REQ-OUT-{i:02d}", "title": "t", "state": state, "start": "2026-10-01", "end": end, "days": days + i}
        for i in range(n)
    ]


@pytest.mark.parametrize(("n", "hidden"), [(15, 0), (16, 1)])
def test_fifteen_open_lead_times_then_a_toggle(n: int, hidden: int) -> None:
    parts = report.lead_html(lead(n, "waiting"), 0)
    assert parts["OPEN"].count("<li hidden data-fold") == hidden
    assert ('id="open-more"' in parts["OPEN_MORE"]) is bool(hidden)


@pytest.mark.parametrize(("n", "listed"), [(10, 10), (11, 10)])
def test_slowest_ten_done(n: int, listed: int) -> None:
    assert report.lead_html(lead(n, "done"), 0)["SLOW"].count("<li ") == listed


@pytest.mark.parametrize(("days", "slow"), [(21, 0), (22, 1)])
def test_lead_times_above_twenty_one_days_count_as_slow(days: int, slow: int) -> None:
    row = {"req": "REQ-OUT-01", "title": "t", "state": "done", "start": "2026-10-01", "end": "2026-11-01", "days": days}
    hist = report.lead_html([row], 0)["HIST"]
    assert f"{slow} took longer than 21 days" in hist
    amber = re.findall(r'style="fill:var\(--risk-m\)" data-tip="(\d+) done', hist)
    assert sum(int(n) for n in amber) == slow


@pytest.mark.parametrize(("progress", "labelled"), [(10, False), (11, True)])
def test_flow_block_label_from_eleven_px(progress: int, labelled: bool) -> None:
    """270 requirements in the tallest column give 1 px per record, so a block of 11 is 11 px high."""
    reqs = [f"REQ-OUT-{i:03d}" for i in range(270)]
    segs = [{"key": "state:done", "word": "done", "cls": "done", "items": reqs[progress:]}]
    segs.append({"key": "state:progress", "word": "in progress", "cls": "progress", "items": reqs[:progress]})
    columns = [{"stage": s, "noun": s.lower(), "segs": []} for s in ("Questions", "Decisions")]
    columns += [
        {"stage": "Requirements", "noun": "requirements", "segs": segs},
        {"stage": "Work packages", "noun": "x", "segs": []},
    ]
    keys = {r: ["state:progress" if r in reqs[:progress] else "state:done"] for r in reqs}
    figure, _pick = report.flow_html(columns, [], {"done": 270 - progress, "progress": progress}, [], keys)
    assert (f">in progress {progress}</text>" in figure) is labelled


@pytest.mark.parametrize(("ident", "label"), [("REQ-OUT-123", "REQ-OUT-123"), ("REQ-OUT-1234", "REQ-OUT-12…")])
def test_pill_shows_ids_up_to_eleven_characters(ident: str, label: str) -> None:
    svg = report.mini_svg(ident, [], [], False, {})
    assert f'style="fill:var(--bg)">{label}</text>' in svg


@pytest.mark.parametrize(("n", "more"), [(3, False), (4, True)])
def test_three_sources_and_three_work_packages_per_mini_graph(n: int, more: bool) -> None:
    rec = {f"A-{i}": (0, "t", "goal", []) for i in range(n)} | {f"b-{i}": (3, "t", "pass", []) for i in range(n)}
    svg = report.mini_svg("REQ-OUT-01", list(rec)[:n], [f"b-{i}" for i in range(n)], False, rec)
    assert svg.count('class="pill"') == 2 * min(n, 3) + 1
    assert svg.count(">+1 more</text>") == (2 if more else 0)


def test_page_script_limits() -> None:
    """7 records per stage in "One record", titles cut after 27 characters past 28, a label every sixth record."""
    assert re.search(r"\bPER_COL = 7\b", SCRIPT_JS) and "c.slice(0, PER_COL)" in SCRIPT_JS
    assert "t.length > 28 ? t.slice(0, 27) + '…' : t" in SCRIPT_JS
    assert re.search(r"\bLABEL_EVERY = 6\b", SCRIPT_JS) and "i % LABEL_EVERY === 0" in SCRIPT_JS


def test_every_loose_end_kind_shows_on_the_page() -> None:
    """Each kind trace reports is a Needs-you card, in progress (open evidence, waiting work) or a quiet line."""
    cards = {"dangling", "evidence-not-passing", "decision-review-open", "research-unmeasured"}
    shown = cards | {"req-without-bead"} | set(report.QUIET)
    kinds = set(re.findall(r'add\(\s*"([a-z-]+)"', (SCRIPT.parent / "loomlib" / "trace.py").read_text()))
    assert kinds and kinds <= shown, kinds - shown
    assert "decision-review-open" not in report.QUIET, "a claim refuses these decisions: it is a blocker"
    assert "research-unmeasured" not in report.QUIET, "a claim refuses work on unmeasured research: it is a blocker"


def review_data(ids: list[str]) -> dict:
    ends = [{"kind": "decision-review-open", "id": d, "detail": "decision changed after confirmation"} for d in ids]
    return {"states": dict.fromkeys(report.STATES, 0), "loose_ends": ends, "matrix": []}


def test_a_decision_changed_after_confirmation_is_a_needs_you_card() -> None:
    ix = report.Index({"records": [["D-004", 1, "Count CRLF as one line end", "cited", []]], "missing": {}})
    line, cards = report.needs_html(ix, review_data(["D-004"]), None)
    assert line == "<b>1 thing needs you:</b> 1 decision changed after confirmation."
    card = re.search(r'<section class="need" aria-labelledby="g-review">(.*?)</section>', cards, re.S)
    assert card and '<h3 id="g-review">1 decision changed after confirmation</h3>' in card.group(1)
    assert 'data-id="D-004" tabindex="0"' in card.group(1)
    assert 'data-copy="/loom:loom-decide" aria-label="Copy /loom:loom-decide"' in card.group(1)
    assert "Also open" not in cards


@pytest.mark.parametrize(("n", "fold"), [(3, False), (4, True)])
def test_review_card_shows_three_rows_then_folds(n: int, fold: bool) -> None:
    ids = [f"D-{i:03d}" for i in range(1, n + 1)]
    _line, cards = report.needs_html(EMPTY, review_data(ids), None)
    assert ("<summary>Show 1 more decisions changed after confirmation</summary>" in cards) is fold


def test_review_items_get_new_since_marks() -> None:
    data = review_data(["D-004", "D-005"])
    assert report.need_keys(data) == ["review|D-004", "review|D-005"]
    previous = {"generated": "2026-12-10T08:00:00Z", "states": {}, "needs": ["review|D-004"]}
    _line, cards = report.needs_html(EMPTY, data, previous)
    assert cards.count('<span class="new">new since 2026-12-10</span>') == 1


def research_data(ids: list[str]) -> dict:
    ends = [{"kind": "research-unmeasured", "id": d, "detail": "measured: not measured"} for d in ids]
    return {"states": dict.fromkeys(report.STATES, 0), "loose_ends": ends, "matrix": []}


def test_a_decision_on_unmeasured_research_is_a_needs_you_card() -> None:
    ix = report.Index({"records": [["D-007", 1, "Sum the bytes, not the lines", "cited", []]], "missing": {}})
    line, cards = report.needs_html(ix, research_data(["D-007"]), None)
    assert line == "<b>1 thing needs you:</b> 1 decision on unmeasured research."
    card = re.search(r'<section class="need" aria-labelledby="g-research">(.*?)</section>', cards, re.S)
    assert card and '<h3 id="g-research">1 decision on unmeasured research</h3>' in card.group(1)
    assert 'data-id="D-007" tabindex="0"' in card.group(1)
    assert 'data-copy="/loom:loom-decide" aria-label="Copy /loom:loom-decide"' in card.group(1)
    assert "Also open" not in cards


@pytest.mark.parametrize(("n", "fold"), [(3, False), (4, True)])
def test_research_card_shows_three_rows_then_folds(n: int, fold: bool) -> None:
    ids = [f"D-{i:03d}" for i in range(1, n + 1)]
    _line, cards = report.needs_html(EMPTY, research_data(ids), None)
    assert ("<summary>Show 1 more decisions on unmeasured research</summary>" in cards) is fold


def test_research_items_get_new_since_marks() -> None:
    data = research_data(["D-007", "D-008"])
    assert report.need_keys(data) == ["research|D-007", "research|D-008"]
    previous = {"generated": "2026-12-10T08:00:00Z", "states": {}, "needs": ["research|D-007"]}
    _line, cards = report.needs_html(EMPTY, data, previous)
    assert cards.count('<span class="new">new since 2026-12-10</span>') == 1


@pytest.mark.parametrize(
    ("kind", "said"),
    [
        ("research-missing", "1 research file missing or without a Basis"),
        ("data-unpinned", "1 data line without a sha256"),
    ],
)
def test_research_and_data_gaps_that_block_nothing_are_quiet_lines(kind: str, said: str) -> None:
    data = {"states": dict.fromkeys(report.STATES, 0), "loose_ends": [{"kind": kind, "id": "D-009", "detail": ""}]}
    line, cards = report.needs_html(EMPTY, data | {"matrix": []}, None)
    assert line == "Nothing needs you right now."
    assert f"<summary>Also open, not urgent: {said}</summary>" in cards
