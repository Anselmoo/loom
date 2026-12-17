"""METRICS.html in the approved standard: the shared page frame and the METRICS reference page.

The page is rendered from data only (no git), from a small tally run and from a synthetic tally
run scaled up ten times, so the tab-stop count can be shown not to grow with the data.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest
from conftest import SCRIPT, loom

from loomlib import metrics_page, report

ASSETS = SCRIPT.parent.parent / "assets"
T0 = dt.datetime(2026, 12, 8, 8, 0, tzinfo=dt.UTC)
SPLIT = dict.fromkeys(("code", "tests", "prose", "records"), 0)
TITLES = (
    "--json reads stdin like a file",
    "CRLF line endings count once",
    "a missing file is named in the error",
    "-w prints words only",
    "a byte order mark is not a word",
    "memory stays flat on large input",
)
FOCUSABLE = re.compile(r"<(a\b[^>]*\shref|button|summary|input|select|textarea)\b|tabindex=\"0\"")


def iso(at: dt.datetime) -> str:
    """A UTC time as the records write it: 2026-12-08T08:00:00Z."""
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def tally_run(scale: int = 1, *, parks: int = 1, overrides: int = 2) -> dict:
    """A synthetic tally run: 6 x scale work packages, 3 commits each, one park, two overrides.

    Work packages after the third claim 20 h later than the first three, so the event axis has a
    quiet stretch of more than 2 hours. Every value is arithmetic, so the run is the same each time.
    """
    beads, commits, pins = [], [], []
    for i in range(6 * scale):
        wid = f"tally-{i + 1}"
        claim = T0 + dt.timedelta(minutes=30 * i) + (dt.timedelta(hours=20) if i % 6 >= 3 else dt.timedelta())
        minutes = 20 + 15 * (i % 6)
        parked = i < parks
        end = claim + dt.timedelta(minutes=minutes)
        verdict = ("PASS", "CONCERNS", "PASS", "BLOCKING", "", "PASS")[i % 6]
        lines = dict(SPLIT)
        for k in range(3):
            split = {**SPLIT, "code": 10 + k, "tests": 5 * k, "records": 200 if k else 0}
            if k == 2 and i % 2:
                split = {**SPLIT, "records": 150}  # a records-only commit: hidden by default
            for cat, n in split.items():
                lines[cat] += n
            commits.append(
                {
                    "sha": f"{i:04x}{k:03x}",
                    "at": iso(claim + dt.timedelta(minutes=5 + 5 * k)),
                    "subject": f"{wid}: {TITLES[i % 6]} ({k})",
                    "split": split,
                }
            )
        beads.append(
            {
                "id": wid,
                "title": TITLES[i % 6],
                "claim": iso(claim),
                "close": None if parked else iso(end),
                "park": {"at": iso(end), "reason": "needs a 1 GB fixture. The runner holds 512 MB."}
                if parked
                else None,
                "lead": 5,
                "closes": 0 if parked else 1 + (i % 3 == 2),
                "off_scope": [],
                "off_scope_reason": "",
                "verdict": "" if parked else verdict,
                "lines": lines,
            }
        )
    for b in beads:
        if b["close"]:
            pins.append(
                {
                    "kind": "close",
                    "at": b["close"],
                    "bead": b["id"],
                    "text": f"{b['id']} closed",
                    "verdict": b["verdict"],
                }
            )
        if b["park"]:
            pins.append(
                {
                    "kind": "park",
                    "at": b["park"]["at"],
                    "bead": b["id"],
                    "text": f"{b['id']} parked",
                    "reason": b["park"]["reason"],
                }
            )
    for n in range(overrides):
        pins.append(
            {
                "kind": "override",
                "at": iso(T0 + dt.timedelta(hours=1 + n)),
                "bead": "",
                "text": f"override README.md by owner: release notes {n}",
                "scope": "README.md",
                "who": "owner",
                "reason": f"release notes {n} go out first. The checklist names README.md as hand-edited.",
            }
        )
    pins.append({"kind": "friction", "at": iso(T0 + dt.timedelta(minutes=50)), "bead": "", "text": "a slow tally"})
    pins.sort(key=lambda p: p["at"])
    run = {cat: sum(c["split"][cat] for c in commits) for cat in SPLIT}
    return {"run": run, "commits": commits, "beads": beads, "pins": pins}


def page(data: dict | None = None) -> str:
    """METRICS.html for `data` (default: one tally run), generated at a fixed time."""
    return metrics_page.render(Path("tally"), Path("tally/loom"), data or tally_run(), generated="2026-12-14T09:12:00Z")


def tab_stops(html: str) -> int:
    """Tab stops in the static page: links, buttons, summaries and tabindex=0, outside hidden parts."""
    html = re.sub(r'<div class="grp" id="hl" hidden>.*?</div>', "", html, flags=re.S)
    html = re.sub(r"<script\b.*?</script>", "", html, flags=re.S)
    html = re.sub(r'(<details class="data"><summary[^>]*>.*?</summary>).*?</details>', r"\1", html, flags=re.S)
    html = re.sub(
        r'(<details class="cards-more"><summary>[^<]*</summary>)<ul class="rows">.*?</ul></details>',
        r"\1",
        html,
        flags=re.S,
    )
    return len(FOCUSABLE.findall(html))


def test_frame_has_header_footer_page_switch_and_one_colour_mode_toggle() -> None:
    html = page()
    assert html.count('<use href="#loom-header"/>') == 1 and html.count('<use href="#loom-footer"/>') == 1
    assert '<symbol id="loom-header"' in html and '<a class="skip" href="#main">Skip to the page</a>' in html
    nav = re.search(r'<nav class="pages" aria-label="loom pages">(.*?)</nav>', html)
    assert nav and nav.group(1) == (
        '<a href="TRACE.html">Trace</a><span aria-hidden="true">·</span><span aria-current="page">Metrics</span>'
    )
    assert html.count('class="theme"') == 1
    assert re.findall(r'data-t="(\w+)"', html) == ["auto", "light", "dark"]
    assert '<span id="theme-label">Colour mode</span>' in html and "loom-theme" in html
    assert '<span class="brand">loom · tally</span>' in html
    assert (
        '<p class="meta">tally · <code>loom/</code> · generated 2026-12-14 09:12 by '
        "<code>loom.py metrics --html</code></p>"
    ) in html
    assert (
        "Written by loom.py metrics --html from git log, evidence records, the override log and friction.md. "
        "No model, no network."
    ) in html
    assert html.count('role="status"') == 1 and '<div id="tip" aria-hidden="true"></div>' in html
    assert report.HERO in html, "the cropped hero sits below the headline numbers"


def test_frame_shared_css_tokens_equal_loom_css() -> None:
    """The frame's shared block carries the same tokens as assets/loom.css, the token source."""
    frame = (ASSETS / "page-frame.html").read_text()
    shared = frame[frame.index("/* shared:begin") : frame.index("/* shared:end */")]
    css = (ASSETS / "loom.css").read_text()
    root = re.search(r":root\{(.*?)\}", css, re.S)
    assert root
    tokens = re.findall(r"(--[\w-]+):([^;}]+)", root.group(1))
    assert len(tokens) > 20
    for name, value in tokens:
        assert f"{name}:{value.strip()}" in shared, name


@pytest.mark.parametrize(
    ("current", "expected"),
    [
        (
            "trace",
            '<span aria-current="page">Trace</span><span aria-hidden="true">·</span><a href="METRICS.html">Metrics</a>',
        ),
        (
            "metrics",
            '<a href="TRACE.html">Trace</a><span aria-hidden="true">·</span><span aria-current="page">Metrics</span>',
        ),
    ],
)
def test_page_switch_marks_the_current_page(current: str, expected: str) -> None:
    assert report.page_nav(current) == expected


def test_page_switch_refuses_an_unknown_page() -> None:
    with pytest.raises(ValueError, match="no page 'flow'"):
        report.page_nav("flow")


def test_frame_never_reads_page_text_as_a_slot() -> None:
    """A page that says <!--FRAME_H1--> in its content keeps that text; slots fill in one pass."""
    html = report.frame(
        page="metrics",
        repo="tally",
        root="loom",
        cmd="metrics --html",
        sources="git log",
        title="t",
        h1="Where",
        generated="now",
        main="<p><!--FRAME_H1--> /*PAGE_CSS*/</p>",
    )
    assert "<p><!--FRAME_H1--> /*PAGE_CSS*/</p>" in html and "<h1>Where</h1>" in html


def test_records_are_hidden_by_default_and_the_chip_brings_them_back() -> None:
    html = page()
    chips = re.findall(r'<button type="button" class="fchip" data-cat="(\w+)" aria-pressed="(\w+)">', html)
    assert chips == [("code", "true"), ("tests", "true"), ("prose", "true"), ("records", "false")]
    assert re.search(r'<polygon class="off" data-cat="records"', html)
    assert re.search(r'<th scope="col" class="n off" data-cat="records">records</th>', html)
    cap = re.search(r'<figcaption id="cap-area">(.*?)</figcaption>', html)
    assert cap and "The chart shows code, tests, prose; records is hidden." in cap.group(1)
    assert cap.group(1).startswith(
        "2,472 lines were added in 18 commits: code 7 %, tests 2 %, prose 0 %, records 91 %."
    )
    # three records-only commits (odd work packages, third commit) start hidden in the table
    assert "Data: commits (15 of 18 rows)" in html
    assert re.search(r'<caption id="c-commits">Commits: 15 of 18 rows, lines in code, tests, prose\.</caption>', html)


def test_legend_gives_every_category_with_its_count() -> None:
    legend = re.search(r'<div class="legend" id="leg-area" aria-hidden="true">(.*?)</div>', page())
    assert legend
    assert re.findall(r'<span data-cat="(\w+)"[^>]*>.*?</svg>\w+ ([\d,]+)</span>', legend.group(1)) == [
        ("code", "162"),
        ("tests", "60"),
        ("prose", "0"),
        ("records", "2,250"),
    ]


def test_no_bead_filter_chips() -> None:
    html = page(tally_run(scale=3))
    assert 'data-f="bead"' not in html
    assert html.count('class="fchip"') == 4


def test_duration_chart_longest_first_with_wait_label_and_park_mark() -> None:
    html = page()
    chart = re.search(r'<svg id="wps"[^>]*>(.*?)</svg>', html, re.S)
    assert chart
    order = re.findall(r'<g class="bar" data-bead="([^"]+)"', chart.group(1))
    assert order == ["tally-6", "tally-5", "tally-4", "tally-3", "tally-2", "tally-1"]
    assert chart.group(1).count('fill="url(#p-lead)"') == 6
    assert ">1 h 35 min<" in chart.group(1) and ">20 min · parked<" in chart.group(1)
    assert chart.group(1).count('class="gap"') == 1


@pytest.mark.parametrize(
    ("minutes", "said"), [(0, "0 min"), (59, "59 min"), (60, "1 h 00 min"), (61, "1 h 01 min"), (1500, "25 h 00 min")]
)
def test_fmt_minutes_at_the_hour(minutes: int, said: str) -> None:
    assert metrics_page.fmt_minutes(minutes) == said


@pytest.mark.parametrize(
    ("lead", "wait"),
    [(5, 5), (0, 0), (30, 30), (31, 30), ("not started", 30), ("in progress", 30), (None, 0)],
)
def test_wait_is_the_lead_capped_at_the_duration(lead: object, wait: int) -> None:
    """A lead past the end is capped; no product commit at all means the whole bar was waiting."""
    bead = {
        "id": "tally-1",
        "title": "",
        "claim": "2026-12-08T08:00:00Z",
        "close": "2026-12-08T08:30:00Z",
        "park": None,
        "lead": lead,
    }
    (row,) = metrics_page.durations([bead], T0)
    assert (row["minutes"], row["wait"], row["state"]) == (30, wait, "closed")


def test_open_work_package_runs_to_now() -> None:
    bead = {"id": "tally-1", "title": "", "claim": "2026-12-08T08:00:00Z", "close": None, "park": None, "lead": 3}
    (row,) = metrics_page.durations([bead], T0 + dt.timedelta(minutes=45))
    assert (row["minutes"], row["state"]) == (45, "open")


def test_highlight_is_mouse_only_and_never_filters_tables() -> None:
    html = page()
    assert '<button type="button" class="btn" id="hl-clear">Clear highlight</button>' in html
    assert re.search(r'<div class="grp" id="hl" hidden>', html)
    script = html[html.index("/* METRICS page */") :]
    highlight = script[script.index("const setHighlight") : script.index("$('hl-clear')")]
    assert "tr.hidden" not in highlight and "applyFilter" not in highlight


def test_one_lane_per_occurring_kind_with_count() -> None:
    data = tally_run()
    lanes = re.findall(
        r'<text x="120" y="[\d.]+" text-anchor="end">([\w-]+) <tspan class="sub">(\d+)</tspan>', page(data)
    )
    assert lanes == [("close", "5"), ("park", "1"), ("override", "2"), ("friction", "1")]
    data["pins"] = [p for p in data["pins"] if p["kind"] == "close"]
    lanes = re.findall(r'text-anchor="end">([\w-]+) <tspan class="sub">', page(data))
    assert lanes == ["close"]


def test_verdicts_sit_beside_the_close_lane() -> None:
    assert ">2 PASS · 1 CONCERNS · 1 BLOCKING · 1 none<" in page()
    pins = [{"kind": "close", "verdict": v} for v in ("", "PASS", "CONCERNS", "PASS", "SKIP", "")]
    assert metrics_page.verdict_line(pins) == "2 PASS · 1 CONCERNS · 1 SKIP · 2 none"
    assert metrics_page.verdict_line([]) == ""


def _times(*minutes: float) -> list[dt.datetime]:
    return [T0 + dt.timedelta(minutes=m) for m in minutes]


@pytest.mark.parametrize(
    ("minutes", "segments"),
    [
        ((), 0),
        ((0,), 1),
        ((0, 0, 0), 1),
        ((0, 120), 1),
        ((0, 120.5), 2),
        ((0, 121), 2),
        ((0, 10, 300, 305, 1000), 3),
    ],
)
def test_quiet_stretches_over_two_hours_are_cut(minutes: tuple[float, ...], segments: int) -> None:
    """Exactly 2 h joins one stretch; anything longer starts a new one."""
    segs = metrics_page.broken_axis(_times(*minutes), 130, 640)
    assert len(segs) == segments


def test_broken_axis_keeps_order_and_fills_the_width() -> None:
    times = _times(0, 1, 2, 3, 4, 5, 600, 1200)
    segs = metrics_page.broken_axis(times, 130, 640)
    xs = [metrics_page.axis_x(segs, t) for t in times]
    assert xs == sorted(xs)
    assert segs[0].x0 == 130 and segs[-1].x1 == pytest.approx(640)
    for a, b in zip(segs, segs[1:], strict=False):
        assert b.x0 - a.x1 == pytest.approx(metrics_page.GAP_W)
    # half by time, half by count: the dense first stretch gets more than its time share
    assert segs[0].x1 - segs[0].x0 > segs[1].x1 - segs[1].x0


def test_quiet_stretch_is_labelled_in_the_chart() -> None:
    chart = re.search(r'<svg id="events"[^>]*>(.*?)</svg>', page(), re.S)
    assert chart
    assert re.findall(r">(\d+) h quiet<", chart.group(1)) == ["21"]
    assert chart.group(1).count('class="brk"') == 1


def test_cards_only_for_parks_and_overrides_newest_first() -> None:
    html = page()
    cards = re.search(r'<section class="need att" aria-labelledby="g-ev">(.*?)</section>', html, re.S)
    assert cards
    assert '<h3 id="g-ev">1 park and 2 overrides</h3>' in cards.group(1)
    whats = re.findall(r"<b>(.*?)</b>", cards.group(1))
    assert whats == ["Override on README.md by owner", "Override on README.md by owner", "tally-1 parked"]
    stamps = re.findall(r'<span class="mut small">([\d: -]+)</span>', cards.group(1))
    assert stamps == sorted(stamps, reverse=True)
    assert cards.group(1).count("data-copy=") == 1
    assert 'data-copy="/loom:loom-claim tally-1" aria-label="Copy /loom:loom-claim tally-1"' in cards.group(1)
    assert "<div>needs a 1 GB fixture.</div>" in cards.group(1)
    assert cards.group(1).count("<summary>more</summary>") == 3
    assert "closed" not in cards.group(1)


def test_no_cards_without_parks_or_overrides() -> None:
    html = page(tally_run(parks=0, overrides=0))
    assert 'class="need' not in html


def test_a_park_on_a_work_package_that_closed_later_has_no_copy() -> None:
    data = tally_run()
    data["beads"][0]["close"] = "2026-12-08T09:00:00Z"
    (card,) = [c for c in metrics_page.cards(data["pins"], data["beads"]) if c["kind"] == "park"]
    assert card["cmd"] == ""


@pytest.mark.parametrize(
    ("text", "first", "rest"),
    [
        ("", "", ""),
        ("one line", "one line", ""),
        ("ends here.", "ends here.", ""),
        ("First. Second.", "First.", "Second."),
        ("v1.2 is out. Then more", "v1.2 is out.", "Then more"),
    ],
)
def test_first_sentence(text: str, first: str, rest: str) -> None:
    assert metrics_page.first_sentence(text) == (first, rest)


def test_no_event_text_list_outside_the_data_table() -> None:
    html = page()
    assert 'class="pins"' not in html
    assert html.count("a slow tally") == 2, "once as a tick tooltip, once in the Data: events table"


def test_ids_are_unique() -> None:
    for data in (tally_run(), tally_run(scale=10), {"run": {}, "commits": [], "beads": [], "pins": []}):
        ids = re.findall(r'\sid="([^"]+)"', page(data))
        assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})


def test_charts_are_images_with_no_focusable_child_described_by_a_short_summary() -> None:
    html = page()
    svgs = re.findall(r'<svg id="(\w+)" role="img" aria-labelledby="([\w-]+)" aria-describedby="([\w-]+)"', html)
    assert svgs == [("area", "h-area", "cap-area"), ("wps", "h-wps", "cap-wps"), ("events", "h-ev", "cap-ev")]
    for svg_id, _name, desc in svgs:
        body = re.search(rf'<svg id="{svg_id}"[^>]*>(.*?)</svg>', html, re.S)
        assert body and not FOCUSABLE.search(body.group(1)) and "tabindex" not in body.group(1)
        cap = re.search(rf'<figcaption id="{desc}">(.*?)</figcaption>', html)
        assert cap and len(cap.group(1)) < 400 and "&quot;Data: " in cap.group(1)
    assert html.count('<pattern id="p-code"') == 1


def test_data_tables_are_the_keyboard_route() -> None:
    html = page()
    for key, label, rows in (("commits", "commits", 18), ("wps", "work packages", 6), ("ev", "events", 9)):
        block = re.search(
            rf'<details class="data"><summary id="s-{key}">Data: {label} \(([^)]*)\)</summary>(.*?)</details>',
            html,
            re.S,
        )
        assert block, key
        assert f"{rows} rows" in block.group(1)
        body = block.group(2)
        assert body.startswith(
            f'<div class="tablewrap" role="region" aria-labelledby="c-{key}" tabindex="0"><table id="t-{key}"'
        )
        assert "<th>" not in body and body.count("<tr") == rows + 1
        assert body.count('<th scope="row">') == rows


def test_empty_run_says_zero_rows_and_draws_no_chart() -> None:
    html = page({"run": {}, "commits": [], "beads": [], "pins": []})
    for key, label in (("commits", "commits"), ("wps", "work packages"), ("ev", "events")):
        assert f'<summary id="s-{key}">Data: {label} (0 rows)</summary>' in html
    assert "aria-describedby" not in html and 'role="img"' not in html
    assert "No commits in this run yet." in html and "No events yet." in html


def test_tab_stops_do_not_grow_with_the_data() -> None:
    """skip, Trace, 3 theme, 4 chips, 3 Data summaries = 12, plus a "more" per card and a Copy per open park."""
    small, large = tally_run(), tally_run(scale=10)
    assert len(large["commits"]) == 10 * len(small["commits"])
    assert tab_stops(page(small)) == 12 + 3 + 1
    assert tab_stops(page(large)) == 12 + 3 + 1
    assert tab_stops(page({"run": {}, "commits": [], "beads": [], "pins": []})) == 12


def test_commits_belong_to_the_work_package_their_subject_or_window_names() -> None:
    beads = [
        {"id": "tally-1", "claim": "2026-12-08T08:00:00Z", "close": "2026-12-08T09:00:00Z", "park": None},
        {"id": "tally-2", "claim": "2026-12-08T08:30:00Z", "close": None, "park": {"at": "2026-12-08T10:00:00Z"}},
    ]
    commits = [
        {"at": "2026-12-08T08:10:00Z", "subject": "count words"},  # inside tally-1 only
        {"at": "2026-12-08T08:40:00Z", "subject": "count words"},  # inside both: nobody
        {"at": "2026-12-08T08:40:00Z", "subject": "tally-2: count words"},  # the subject decides
        {"at": "2026-12-08T09:30:00Z", "subject": "count words"},  # inside tally-2 only
        {"at": "2026-12-08T11:00:00Z", "subject": "chore: format"},  # outside every window
        {"at": "2026-12-08T08:10:00Z", "subject": "tally-10: other"},  # no such id: the window decides
    ]
    metrics_page.attribute(commits, beads)
    assert [c["bead"] for c in commits] == ["tally-1", "", "tally-2", "tally-2", "", "tally-1"]


def test_headline_close_runs_count_closed_work_packages_only() -> None:
    nums = {h["key"]: h["value"] for h in metrics_page.headline(tally_run())}
    assert nums["closes"] == "1.4"  # 7 close runs over 5 closed; the parked one is not counted
    assert nums["lead"] == "5 min"
    assert metrics_page.headline({"run": {}, "beads": []})[2]["value"] == "-"


def test_page_script_escapes_closing_tags_in_the_data_island() -> None:
    data = tally_run()
    data["commits"][0]["subject"] = "</script><b>x"
    html = page(data)
    island = re.search(r'<script type="application/json" id="metrics-data">(.*?)</script>', html, re.S)
    assert island and "</" not in island.group(1)
    assert "&lt;/script&gt;&lt;b&gt;x" in html


def test_frame_matches_the_metrics_reference_page_byte_for_byte() -> None:
    """The shared CSS block and the theme script are the accepted reference's, so TRACE can share them."""
    frame = (ASSETS / "page-frame.html").read_text()
    ref = (ASSETS / "design" / "metrics-reference.html").read_text()

    def shared(text: str) -> str:
        return text[text.index("/* shared:begin") : text.index("/* shared:end */")]

    def theme(text: str) -> list[str]:
        return re.findall(r"<script>\n\{const r=document\.documentElement.*?</script>", text, re.S)

    assert shared(frame) == shared(ref)
    assert len(theme(frame)) == 1 and theme(frame) == theme(ref)


def test_commits_are_drawn_in_time_order_whatever_git_log_says() -> None:
    data = tally_run()
    data["commits"].reverse()
    html = page(data)
    xs = [float(x) for x in re.findall(r'<circle class="pt" r="3" cx="([\d.]+)"', html)]
    assert xs == sorted(xs) and len(xs) == 18
    times = re.findall(r'<tr data-i="\d+" data-cats="[^"]*"(?: hidden)?><th scope="row">([\d: -]+)</th>', html)
    assert times[:18] == sorted(times[:18])


def test_axis_labels_never_overlap_on_many_short_stretches() -> None:
    """Twelve single events 3 h apart: twelve stretches, labels only where they fit."""
    segs = metrics_page.broken_axis(_times(*(180 * k for k in range(12))), 130, 640)
    assert len(segs) == 12
    svg = metrics_page.axis_marks(segs, 100)
    for row in ("120",):
        lefts = []
        for x, anchor in re.findall(rf'<text x="([\d.]+)" y="{row}"(?: text-anchor="(\w+)")? class="sub">', svg):
            shift = {"middle": metrics_page.LABEL_W / 2, "end": metrics_page.LABEL_W}.get(anchor, 0)
            lefts.append(float(x) - shift)
        assert lefts, row
        assert all(b - a >= metrics_page.LABEL_W + 4 for a, b in zip(lefts, lefts[1:], strict=False)), (row, lefts)
    assert svg.count('class="brk"') == 11, "every cut keeps its mark even when its label is left out"


@pytest.mark.parametrize(("left", "placed"), [(63.9, False), (64, True), (64.1, True)])
def test_label_placement_needs_4_px_clear_of_the_last_label(left: float, placed: bool) -> None:
    row = [60.0]
    assert metrics_page._place(row, left) is placed


def test_rows_with_no_lines_at_all_stay_in_the_tables() -> None:
    """A work package claimed but without lines, and a commit touching only other files, are never hidden."""
    data = tally_run()
    data["beads"].append(
        {
            "id": "tally-99",
            "title": "",
            "claim": "2026-12-09T09:00:00Z",
            "close": None,
            "park": None,
            "lead": "not started",
            "closes": 0,
            "off_scope": "n/a",
            "off_scope_reason": "",
            "verdict": "",
            "lines": {},
        }
    )
    data["commits"].append({"sha": "abc", "at": "2026-12-09T09:10:00Z", "subject": "chore: tidy", "split": dict(SPLIT)})
    html = page(data)
    assert "Data: work packages (7 rows)" in html
    assert "Data: commits (16 of 19 rows)" in html
    row = re.search(r'<tr data-i="\d+" data-cats=""( hidden)?><th scope="row">tally-99</th>', html)
    assert row and not row.group(1)


@pytest.mark.parametrize("stretches", [2, 3, 6])
def test_every_cut_is_labelled_while_the_stretches_fit(stretches: int) -> None:
    """Each stretch is at least MIN_SEG wide, so neighbouring "N h quiet" labels always clear each other."""
    times = _times(*(180 * k for k in range(stretches)))
    times += [times[0]] * 40  # one dense stretch takes most of the width
    segs = metrics_page.broken_axis(times, 130, 640)
    assert min(s.x1 - s.x0 for s in segs) >= metrics_page.MIN_SEG
    svg = metrics_page.axis_marks(segs, 100)
    assert svg.count(" h quiet</text>") == stretches - 1


def test_verdicts_are_escaped_in_the_chart() -> None:
    data = tally_run()
    for p in data["pins"]:
        if p["kind"] == "close":
            p["verdict"] = "<b>"
    assert "5 &lt;b&gt;" in page(data)


@pytest.mark.parametrize(
    ("minutes", "said"),
    [
        ((0,), "1 event: 1 friction. The table"),
        ((0, 0), "2 events: 2 friction. 2 of them fall at Tue 08:00. The table"),
        ((0, 1), "2 events: 2 friction. 2 of them fall between Tue 08:00 and Tue 08:01. The table"),
    ],
)
def test_event_caption_for_one_event_and_one_minute(minutes: tuple[float, ...], said: str) -> None:
    pins = [{"kind": "friction", "at": iso(t), "bead": "", "text": "slow"} for t in _times(*minutes)]
    segs = metrics_page.broken_axis(_times(*minutes), 130, 640)
    assert metrics_page.event_caption(pins, segs).startswith(said)
    assert metrics_page.axis_marks(segs, 100).count(">Tue 08:00<") == 1


def _bead(bid: str, claim: str, close: str | None = None, **more: object) -> dict:
    """A work package row as `beads()` returns it, with no lines and no lead unless given."""
    row = {
        "id": bid,
        "title": "",
        "claim": claim,
        "close": close,
        "park": None,
        "lead": None,
        "closes": 1 if close else 0,
        "off_scope": [],
        "off_scope_reason": "",
        "verdict": "",
        "lines": {},
        "base": "",
    }
    return row | more


def test_branch_beats_window_beats_subject() -> None:
    """The bead's branch decides first; then the one claim-to-close window; then the id in the subject."""
    beads = [
        _bead("tally-1", "2026-12-08T08:00:00Z", "2026-12-08T09:00:00Z"),
        _bead("tally-2", "2026-12-08T08:30:00Z", "2026-12-08T10:00:00Z"),
    ]
    commits = [
        {"full": "a1", "at": "2026-12-08T08:10:00Z", "subject": "tally-2: parser"},  # branch says tally-2
        {"full": "a2", "at": "2026-12-08T08:10:00Z", "subject": "tally-2: parser"},  # window says tally-1
        {"full": "a3", "at": "2026-12-08T08:40:00Z", "subject": "tally-2: parser"},  # two windows: subject
        {"full": "a4", "at": "2026-12-08T11:00:00Z", "subject": "tally-1 docs"},  # no window: subject
        {"full": "a5", "at": "2026-12-08T11:00:00Z", "subject": "chore: format"},  # nothing links
    ]
    metrics_page.attribute(commits, beads, {"a1": "tally-2"})
    assert [c["bead"] for c in commits] == ["tally-2", "tally-1", "tally-2", "tally-1", ""]


@pytest.mark.parametrize(
    ("at", "bead"),
    [
        ("2026-12-08T07:59:59Z", ""),
        ("2026-12-08T08:00:00Z", "tally-1"),
        ("2026-12-08T09:00:00Z", "tally-1"),
        ("2026-12-08T09:00:01Z", ""),
    ],
)
def test_window_includes_claim_and_close_exactly(at: str, bead: str) -> None:
    commits = [{"at": at, "subject": "parser"}]
    metrics_page.attribute(commits, [_bead("tally-1", "2026-12-08T08:00:00Z", "2026-12-08T09:00:00Z")])
    assert commits[0]["bead"] == bead


def _git(repo: Path, *args: str, at: str = "") -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if at:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = at
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True, env=env).stdout


def test_collect_links_commits_on_the_bead_branch(tmp_path: Path) -> None:
    """Commits on bead/tally-1 belong to tally-1 though their subjects name no id and tally-2's window holds them."""
    repo = tmp_path
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.org")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / ".loom.toml").write_text(
        'root = "loom"\ntracker = "file"\n\n[metrics]\ncode = ["src/"]\ntests = ["tests/"]\n'
    )
    (repo / ".gitignore").write_text("loom/\n")
    (repo / "src").mkdir()
    (repo / "src" / "tally.py").write_text("x = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "chore: init", at="2026-12-08T07:00:00Z")
    base = _git(repo, "rev-parse", "HEAD").strip()
    _git(repo, "checkout", "-qb", "bead/tally-1")
    for minutes, rel in ((20, "src/count.py"), (40, "tests/test_count.py")):
        (repo / rel).parent.mkdir(exist_ok=True)
        (repo / rel).write_text("a\nb\nc\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "count words", at=f"2026-12-08T08:{minutes:02d}:00Z")
    _git(repo, "checkout", "-q", "main")
    root = repo / "loom"
    for bid, claim, close in (
        ("tally-1", "2026-12-08T08:00:00Z", "2026-12-08T09:00:00Z"),
        ("tally-2", "2026-12-08T08:10:00Z", "2026-12-08T08:50:00Z"),
    ):
        (root / "evidence" / bid).mkdir(parents=True)
        (root / "evidence" / bid / "record.toml").write_text(
            f'schema = "evidence/2"\nbead = "{bid}"\n\n[before]\nsha = "{base}"\nexit = 1\nat = "{claim}"\n\n'
            f'[after]\nexit = 0\nat = "{close}"\n'
        )
    data = metrics_page.collect(repo, root)
    linked = [(c["subject"], c["bead"]) for c in data["commits"]]
    assert linked == [("count words", "tally-1"), ("count words", "tally-1")]
    (row,) = [r for r in metrics_page.durations(metrics_page.with_leads(data), T0) if r["id"] == "tally-1"]
    assert (row["minutes"], row["wait"]) == (60, 20), "the first product commit on the branch ends the wait"


def test_open_bar_tooltip_says_hours() -> None:
    data = tally_run()
    data["beads"].append(_bead("tally-99", "2026-12-12T00:00:00Z", lead="not started"))
    html = page(data)
    tip = re.search(r'data-bead="tally-99" data-tip="([^"]+)"', html)
    assert tip and "from claim to now, 57 h 12 min of it waiting" in tip.group(1)


@pytest.mark.parametrize(
    ("peak", "step"),
    [(0, 1), (1, 1), (4, 1), (5, 2), (8, 2), (9, 5), (20, 5), (21, 10), (35, 10), (40, 10), (41, 20), (2001, 1000)],
)
def test_nice_step_gives_at_most_five_ticks(peak: int, step: int) -> None:
    assert metrics_page.nice_step(peak) == step
    assert max(peak, 1) / step <= 4


def test_added_lines_have_a_labelled_y_axis_that_follows_the_shown_lines() -> None:
    """35 lines of code with records hidden read as 35, not as the height of the plot."""
    data = tally_run()
    for c in data["commits"]:
        c["split"] = {**SPLIT, "records": 500}
    data["commits"][0]["split"] = {**SPLIT, "code": 35, "records": 500}
    html = page(data)
    axis = re.search(r'<g id="area-y"[^>]*>(.*?)</g>', html, re.S)
    assert axis
    assert re.findall(r'class="sub">([\d,]+)</text>', axis.group(1)) == ["0", "10", "20", "30"]
    assert ">lines</text>" in axis.group(1)
    script = html[html.index("/* METRICS page */") :]
    assert "niceStep" in script and "area-y" in script, "the page script redraws the y-axis after a chip toggle"


@pytest.mark.parametrize("cuts", [1, 5, 11, 12, 13, 20, 40, 119])
def test_broken_axis_stays_inside_its_width_for_any_number_of_cuts(cuts: int) -> None:
    """Widths never go negative and x stays monotone in [x0, x1]; beyond MAX_CUTS the shortest cuts are joined."""
    times = _times(*(180 * k + (k % 3) * 20 for k in range(cuts + 1)))
    segs = metrics_page.broken_axis(times, 130, 640)
    assert len(segs) == min(cuts, metrics_page.MAX_CUTS) + 1
    assert all(s.x1 >= s.x0 for s in segs)
    assert segs[0].x0 == 130 and segs[-1].x1 == pytest.approx(640)
    edges = [e for s in segs for e in (s.x0, s.x1)]
    assert edges == sorted(edges)
    xs = [metrics_page.axis_x(segs, t) for t in times]
    assert xs == sorted(xs) and 130 <= xs[0] and xs[-1] <= 640 + 1e-9


def test_beyond_the_cap_the_longest_quiet_stretches_stay_cut() -> None:
    hours = [3] * 12 + [30]  # 13 quiet stretches: the 30 h one must stay a cut
    times, at = [T0], T0
    for h in hours:
        at += dt.timedelta(hours=h)
        times.append(at)
    segs = metrics_page.broken_axis(times, 130, 640)
    gaps = [round((b.first - a.last).total_seconds() / 3600) for a, b in zip(segs, segs[1:], strict=False)]
    assert len(gaps) == metrics_page.MAX_CUTS and 30 in gaps


def _quiet_labels(svg: str) -> list[tuple[float, float, str]]:
    """(row y, left edge, text) of every quiet label, from its centre and its text length."""
    out = []
    for x, y, text in re.findall(
        r'<text x="([\d.]+)" y="([\d.]+)" text-anchor="middle" class="sub q">([^<]+)</text>', svg
    ):
        width = metrics_page.QUIET_W if text.endswith("quiet") else metrics_page.QUIET_SHORT_W
        out.append((float(y), float(x) - width / 2, text))
    return out


@pytest.mark.parametrize("cuts", [1, 6, 7, 12, 13, 40])
def test_every_cut_shows_its_quiet_label_without_overlap(cuts: int) -> None:
    times = _times(*(180 * k for k in range(cuts + 1)))
    segs = metrics_page.broken_axis(times, 130, 640)
    svg = metrics_page.axis_marks(segs, 100)
    labels = _quiet_labels(svg)
    assert len(labels) == len(segs) - 1 == svg.count('class="brk"')
    for row in {y for y, _left, _text in labels}:
        lefts = sorted((left, text) for y, left, text in labels if y == row)
        for (a, ta), (b, _tb) in zip(lefts, lefts[1:], strict=False):
            width = metrics_page.QUIET_W if ta.endswith("quiet") else metrics_page.QUIET_SHORT_W
            assert b - a >= width + 4, (row, lefts)


@pytest.mark.parametrize(
    ("width", "centred", "end_label"),
    [(60, True, False), (60.5, False, False), (150, False, False), (150.5, False, True)],
)
def test_time_labels_switch_at_60_and_150_px(width: float, centred: bool, end_label: bool) -> None:
    seg = metrics_page.Segment(T0, T0 + dt.timedelta(hours=1), T0, T0 + dt.timedelta(minutes=40), 3, 130, 130 + width)
    svg = metrics_page.axis_marks([seg], 100)
    assert ('text-anchor="middle" class="sub">Tue 08:00' in svg) is centred
    assert (">Tue 08:40<" in svg) is end_label


@pytest.mark.parametrize(
    ("longest", "step"),
    [
        (1, 15),
        (90, 15),
        (91, 30),
        (180, 30),
        (181, 60),
        (360, 60),
        (361, 120),
        (10080 * 6, 10080),
        (10080 * 6 + 1, 10080),
    ],
)
def test_axis_step_keeps_the_duration_axis_to_six_ticks(longest: int, step: int) -> None:
    assert metrics_page._axis_step(longest) == step
    if longest <= 10080 * 6:
        assert longest // step <= 6


@pytest.mark.parametrize(
    ("minutes", "said"), [(0, "0"), (15, "15 min"), (59, "59 min"), (60, "1 h"), (61, "1 h 01 min"), (120, "2 h")]
)
def test_tick_text_says_whole_hours_short(minutes: int, said: str) -> None:
    assert metrics_page._tick_text(minutes) == said


@pytest.mark.parametrize(
    ("part", "whole", "pct"), [(0, 0, 0), (1, 8, 13), (1, 200, 1), (1, 201, 0), (3, 8, 38), (8, 8, 100)]
)
def test_pct_rounds_half_up(part: int, whole: int, pct: int) -> None:
    assert metrics_page._pct(part, whole) == pct


def test_cards_beyond_four_fold_behind_one_show_all() -> None:
    data = tally_run(scale=4, parks=12, overrides=20)
    html = page(data)
    cards = re.search(r'<section class="need att" aria-labelledby="g-ev">(.*)</section>', html, re.S)
    assert cards
    shown = cards.group(1).split('<details class="cards-more">')[0]
    assert shown.count('<li class="row">') == metrics_page.CARD_LIMIT
    assert '<details class="cards-more"><summary>Show all 32</summary>' in cards.group(1)
    assert cards.group(1).count('<li class="row">') == 32


@pytest.mark.parametrize(("parks", "overrides"), [(0, 0), (1, 2), (4, 0), (12, 20), (24, 60)])
def test_default_tab_stops_stay_bounded_however_many_cards(parks: int, overrides: int) -> None:
    """12 frame and chart stops, at most 4 cards with "more" and Copy each, one "Show all"."""
    html = page(tally_run(scale=10, parks=parks, overrides=overrides))
    assert tab_stops(html) <= 12 + 2 * metrics_page.CARD_LIMIT + 1 == 21


def test_clear_highlight_hands_focus_to_the_work_package_chart() -> None:
    html = page()
    assert re.search(r'<figure id="fig-wps" tabindex="-1">', html)
    script = html[html.index("/* METRICS page */") :]
    clear = script[script.index("$('hl-clear').addEventListener") :]
    assert "$('fig-wps').focus()" in clear.split("\n")[0]


def _repo(tmp_path: Path) -> tuple[Path, str]:
    """A git repo with one init commit, metrics prefixes for src/ and tests/, and the loom root ignored."""
    repo = tmp_path
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.org")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / ".loom.toml").write_text(
        'root = "loom"\ntracker = "file"\n\n[metrics]\ncode = ["src/"]\ntests = ["tests/"]\n'
    )
    (repo / ".gitignore").write_text("loom/\n")
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init", at="2026-12-08T07:00:00Z")
    return repo, _git(repo, "rev-parse", "HEAD").strip()


def _put(repo: Path, rel: str, subject: str, at: str) -> None:
    (repo / rel).parent.mkdir(exist_ok=True)
    (repo / rel).write_text("a\nb\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", subject, at=at)


def _record(repo: Path, bid: str, base: str, claim: str, *, close: str = "", park: str = "", extra: str = "") -> None:
    folder = repo / "loom" / "evidence" / bid
    folder.mkdir(parents=True)
    text = f'schema = "evidence/2"\nbead = "{bid}"\n\n[before]\nsha = "{base}"\nexit = 1\nat = "{claim}"\n{extra}'
    if close:
        text += f'\n[after]\nexit = 0\nat = "{close}"\n\n[pace]\nlead = 10\ncloses = 1\n'
    if park:
        text += f'\n[park]\nreason = "blocked."\nat = "{park}"\n'
    (folder / "record.toml").write_text(text)


def test_a_lead_measured_on_this_checkout_never_beats_the_bead_branch(tmp_path: Path) -> None:
    """tally-1 parks on its unmerged branch; tally-2's merged commit would give a measured lead of 120 min."""
    repo, base = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "bead/tally-1")
    _put(repo, "src/one.py", "count words", "2026-12-08T08:20:00Z")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "checkout", "-qb", "bead/tally-2")
    _put(repo, "src/two.py", "parser", "2026-12-08T10:00:00Z")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge two", "bead/tally-2", at="2026-12-08T10:30:00Z")
    _record(repo, "tally-1", base, "2026-12-08T08:00:00Z", park="2026-12-08T09:00:00Z")
    _record(repo, "tally-2", base, "2026-12-08T08:00:00Z", close="2026-12-08T10:30:00Z")
    data = metrics_page.collect(repo, repo / "loom")
    waits = {r["id"]: r["wait"] for r in metrics_page.durations(metrics_page.with_leads(data), T0)}
    assert waits == {"tally-1": 20, "tally-2": 10}, "the stored lead stays; the branch's first commit beats the measure"


def test_a_catch_up_merge_does_not_take_another_beads_commits(tmp_path: Path) -> None:
    """bead/tally-4 merges main after tally-3 landed: tally-3's commit stays tally-3's (first-parent history)."""
    repo, base = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "bead/tally-3")
    _put(repo, "src/three.py", "count words", "2026-12-08T08:20:00Z")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge three", "bead/tally-3", at="2026-12-08T08:40:00Z")
    _git(repo, "branch", "-D", "bead/tally-3")
    _git(repo, "checkout", "-qb", "bead/tally-4", base)
    _put(repo, "src/four.py", "parser", "2026-12-08T10:20:00Z")
    _git(repo, "merge", "-q", "--no-ff", "-m", "catch up", "main", at="2026-12-08T10:30:00Z")
    _git(repo, "checkout", "-q", "main")
    _record(repo, "tally-3", base, "2026-12-08T08:00:00Z", close="2026-12-08T08:40:00Z")
    _record(repo, "tally-4", base, "2026-12-08T10:00:00Z", close="2026-12-08T11:00:00Z")
    data = metrics_page.collect(repo, repo / "loom")
    linked = {c["subject"]: c["bead"] for c in data["commits"]}
    assert linked == {"count words": "tally-3", "merge three": "tally-3", "parser": "tally-4", "catch up": "tally-4"}


def test_a_commit_on_two_bead_branches_belongs_to_neither_by_branch(tmp_path: Path) -> None:
    """bead/tally-6 starts from bead/tally-5: the shared commit is left to the window and the subject."""
    repo, base = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "bead/tally-5")
    _put(repo, "src/five.py", "shared step", "2026-12-08T08:20:00Z")
    _git(repo, "checkout", "-qb", "bead/tally-6")
    _put(repo, "src/six.py", "own step", "2026-12-08T08:30:00Z")
    _git(repo, "checkout", "-q", "main")
    rows = [{"id": "tally-5", "base": base}, {"id": "tally-6", "base": base}]
    branches = {"tally-5": ["bead/tally-5"], "tally-6": ["bead/tally-6"]}
    owners = metrics_page.branch_owners(repo, rows, branches)
    by_subject = {_git(repo, "log", "-1", "--format=%s", sha).strip(): bid for sha, bid in owners.items()}
    assert by_subject == {"own step": "tally-6"}


@pytest.mark.parametrize(
    ("ref", "owner"),
    [
        ("bead/tally-1", "tally-1"),
        ("tally-1", "tally-1"),
        ("bead/tally-10", "tally-10"),
        ("bead/tally-1-parser", "tally-1"),
        ("feat/tally-1.x", None),
        ("bead/tally-1.2", "tally-1.2"),
        ("bead/tally-100", None),
        ("xtally-1", None),
        ("main", None),
    ],
)
def test_a_branch_names_an_id_as_a_whole_token_and_the_longest_id_wins(ref: str, owner: str | None) -> None:
    assert metrics_page.branch_owner(ref, ["tally-1", "tally-10", "tally-1.2"]) == owner


def test_branch_from_the_claim_file_and_from_the_record(tmp_path: Path) -> None:
    """A branch that names no id still links: through the claim file while claimed, through [before] branch after."""
    repo, base = _repo(tmp_path)
    for ref in ("feature-a", "feature-b", "gone"):
        _git(repo, "branch", ref)
    claims = repo / "loom" / ".state" / "claims"
    claims.mkdir(parents=True)
    (claims / "feature-a.toml").write_text('bead = "tally-1"\nbranch = "feature-a"\n')
    rows = [
        {"id": "tally-1", "base": base, "branch": ""},
        {"id": "tally-2", "base": base, "branch": "feature-b"},
        {"id": "tally-3", "base": base, "branch": "gone-too"},
    ]
    assert metrics_page.bead_branches(repo, repo / "loom", rows) == {"tally-1": ["feature-a"], "tally-2": ["feature-b"]}


def test_open_stores_the_branch_in_the_before_state(repo: Path) -> None:
    assert loom.main(["open", "tl-b1n.1", "--run", "test -f src/feature.txt"]) == 0
    rec = tomllib.loads((repo / "loom" / "evidence" / "tl-b1n.1" / "record.toml").read_text())
    assert rec["before"]["branch"] == "slice/tl-b1n.1"


def test_beads_read_the_branch_and_keep_only_a_stored_lead(tmp_path: Path) -> None:
    repo, base = _repo(tmp_path)
    _record(repo, "tally-1", base, "2026-12-08T08:00:00Z", extra='branch = "feature-a"\n')
    _record(repo, "tally-2", base, "2026-12-08T08:00:00Z", close="2026-12-08T09:00:00Z")
    rows = {b["id"]: b for b in metrics_page.beads(repo, repo / "loom")}
    assert rows["tally-1"]["branch"] == "feature-a" and rows["tally-1"]["lead"] is None
    assert rows["tally-2"]["lead"] == 10


@pytest.mark.parametrize(
    ("stored", "measured", "linked", "wait"),
    [
        (7, 5, "2026-12-08T08:20:00Z", 7),
        (0, None, "2026-12-08T08:20:00Z", 0),
        ("not started", 5, "2026-12-08T08:20:00Z", 20),
        ("in progress", None, "2026-12-08T08:20:00Z", 20),
        ("not started", 5, None, 60),
        (None, 5, "2026-12-08T08:20:00Z", 20),
        (None, "not started", "2026-12-08T08:20:00Z", 20),
        (None, 5, None, 5),
        (None, "not started", None, 60),
        (None, None, None, 0),
    ],
)
def test_lead_rule_stored_then_linked_commit_then_measured(
    stored: object, measured: object, linked: str | None, wait: int
) -> None:
    """Decision table: the record's own lead wins; else the first linked product commit; else the measured lead."""
    commits = [{"at": "2026-12-08T08:05:00Z", "subject": "s", "bead": "tally-1", "split": {**SPLIT, "records": 9}}]
    if linked:
        commits.append({"at": linked, "subject": "s", "bead": "tally-1", "split": {**SPLIT, "code": 3}})
    bead = _bead("tally-1", "2026-12-08T08:00:00Z", "2026-12-08T09:00:00Z", lead=stored, measured_lead=measured)
    data = {"run": {}, "beads": [bead], "commits": commits, "pins": []}
    (row,) = metrics_page.durations(metrics_page.with_leads(data), T0)
    assert row["wait"] == wait


def test_the_table_shows_the_lead_the_chart_draws() -> None:
    data = tally_run()
    data["beads"][1] |= {"lead": None, "measured_lead": "not started"}
    data["commits"] = [c | {"bead": c["subject"].split(":")[0]} for c in data["commits"]]
    html = page(data)
    row = re.search(r'<th scope="row">tally-2</th>(.*?)</tr>', html)
    assert row
    cells = re.findall(r"<td[^>]*>([^<]*)</td>", row.group(1))
    assert cells[3] == "5", "Lead (min) from the first linked commit, like the bar"
    assert "not started" not in row.group(1)


@pytest.mark.parametrize(("cards", "folded"), [(4, False), (5, True)])
def test_the_fold_starts_at_the_fifth_card(cards: int, folded: bool) -> None:
    html = page(tally_run(parks=0, overrides=cards))
    assert ('<details class="cards-more">' in html) is folded
    assert html.count('<li class="row">') == cards


@pytest.mark.parametrize("cuts", [13, 119])
def test_exactly_the_twelve_longest_quiet_stretches_are_cut_and_labelled(cuts: int) -> None:
    times = _times(*(180 * k + (k % 5) * 10 for k in range(cuts + 1)))
    segs = metrics_page.broken_axis(times, 130, 640)
    assert len(segs) - 1 == metrics_page.MAX_CUTS == 12
    svg = metrics_page.axis_marks(segs, 100)
    assert svg.count('class="brk"') == 12 == len(_quiet_labels(svg))
    raw = sorted(
        (b - a for a, b in zip(sorted(times), sorted(times)[1:], strict=False) if b - a > metrics_page.QUIET),
        reverse=True,
    )
    kept = sorted(((b.first - a.last) for a, b in zip(segs, segs[1:], strict=False)), reverse=True)
    assert kept == raw[:12]
