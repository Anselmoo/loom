"""TRACE.html in the accepted standard: the shared page frame and the TRACE reference page.

The page is rendered from the synthetic tally project (tally_trace.py) at scale 1 (21
requirements: the strip) and scale 10 (210: the segmented bar), so the tab-stop count can be
shown not to grow with the data. A small stdlib HTML parser counts tab stops the way a browser
does before any script runs: native controls and tabindex >= 0, minus tabindex=-1, `hidden`
subtrees and the content of closed <details>.
"""

from __future__ import annotations

import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pytest
from conftest import SCRIPT, loom
from tally_trace import TODAY, write_tally

from loomlib import flow, report, trace

ASSETS = SCRIPT.parent.parent / "assets"
NETWORK = re.compile(r"""(src|href)\s*=\s*["']https?:|\bfetch\s*\(|\bimport\s*\(|@import""")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NATIVE = {"button", "select", "textarea", "input"}


class Audit(HTMLParser):
    """Tab stops and focusable elements inside role=img, from the HTML as written."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, dict]] = []
        self.stops: list[str] = []
        self.in_img: list[str] = []

    def _blocked(self, tag: str) -> bool:
        for i, (name, attrs) in enumerate(self.stack):
            if "hidden" in attrs:
                return True
            if name == "details" and "open" not in attrs:
                is_summary = tag == "summary" and i == len(self.stack) - 1
                if not is_summary:
                    return True
        return False

    def _focusable(self, tag: str, attrs: dict) -> bool:
        if attrs.get("tabindex") is not None:
            return int(attrs["tabindex"]) >= 0
        if tag == "a":
            return "href" in attrs
        if tag == "summary":
            return bool(self.stack) and self.stack[-1][0] == "details"
        return tag in NATIVE and attrs.get("type") != "hidden"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if any(a.get("role") == "img" for _n, a in self.stack) and (
            "tabindex" in found or tag in NATIVE or (tag == "a" and "href" in found)
        ):
            self.in_img.append(f"{tag} {found}")
        if self._focusable(tag, found) and not self._blocked(tag):
            self.stops.append(f"{tag}#{found.get('id') or found.get('data-id') or found.get('class') or ''}")
        if tag not in VOID:
            self.stack.append((tag, found))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def audit(html: str) -> Audit:
    a = Audit()
    a.feed(re.sub(r"<script\b.*?</script>", "", html, flags=re.S))
    return a


def tally(repo: Path, scale: int = 1, **kw: int) -> tuple[Path, dict]:
    shutil.rmtree(repo / "loom")
    planted = write_tally(repo / "loom", scale, **kw)
    return repo / "loom", planted


def page(repo: Path, scale: int = 1, previous: dict | None = None, **kw: int) -> str:
    root, _planted = tally(repo, scale, **kw)
    return render(repo, root, previous)


def render(repo: Path, root: Path, previous: dict | None = None) -> str:
    g = trace.build(repo, root)
    data = dict(trace.as_dict(g), flow=report.trace_flow(g, TODAY))
    return report.render_trace(repo.name, "loom", data, previous, TODAY)


def island(html: str) -> dict:
    found = re.search(r'<script type="application/json" id="trace-data">(.*?)</script>', html, re.S)
    assert found and "</" not in found.group(1)
    return json.loads(found.group(1))


# ---------------------------------------------------------------- frame


def test_frame_has_header_footer_page_switch_and_one_colour_mode_toggle(repo: Path) -> None:
    html = page(repo)
    nav = re.search(r'<nav class="pages" aria-label="loom pages">(.*?)</nav>', html)
    assert nav and nav.group(1) == (
        '<span aria-current="page">Trace</span><span aria-hidden="true">·</span><a href="METRICS.html">Metrics</a>'
    )
    assert html.count('<use href="#loom-header"/>') == 1 and html.count('<use href="#loom-footer"/>') == 1
    assert html.count('class="theme"') == 1 and '<a class="skip" href="#main">Skip to the page</a>' in html
    assert f'<span class="brand">loom · {repo.name}</span>' in html
    assert "generated 2026-12-14 09:12 by <code>loom.py trace --html</code></p>" in html
    assert (
        "Written by loom.py trace --html from field lines, work packages and evidence records. No model, no network."
    ) in html
    assert html.count('role="status"') == 1 and html.count('<div id="tip" aria-hidden="true"></div>') == 1
    assert report.HERO in html and "<h1>Where the chain stands</h1>" in html
    assert html.index('id="needline"') < html.index('class="meta"'), "the needs line sits under the H1"


def test_frame_shared_block_matches_the_trace_reference_page_byte_for_byte() -> None:
    frame = (ASSETS / "page-frame.html").read_text()
    ref = (ASSETS / "design" / "trace-reference.html").read_text()

    def shared(text: str) -> str:
        return text[text.index("/* shared:begin") : text.index("/* shared:end */")]

    assert shared(frame) == shared(ref)
    assert "prototype" not in ref.lower() and "owner" not in ref.lower()
    assert '<a href="metrics-reference.html">Metrics</a>' in ref


def test_page_is_offline_and_uses_tokens_only(repo: Path) -> None:
    html = page(repo)
    assert not NETWORK.search(html)
    css = re.search(r"<style>(.*?)</style>", (ASSETS / "report-template.html").read_text(), re.S)
    assert css and not re.search(r"#[0-9a-fA-F]{3,8}\b", css.group(1)), "a colour outside the tokens"
    sizes = [
        float(s)
        for s in re.findall(r"(\d+(?:\.\d+)?)px\s+var\(--(?:font|mono)\)|font-size:\s*(\d+(?:\.\d+)?)px", css.group(1))
        for s in s
        if s
    ]
    assert sizes and min(sizes) >= 12, f"text below the 12 px floor: {min(sizes)}"
    assert re.search(r"(?<![\w-])button\{min-height:24px;min-width:24px\}", css.group(1))
    assert re.search(r"@media \(pointer:coarse\)\{[^}]*min-height:44px", css.group(1))
    script = (ASSETS / "report-template.html").read_text().split("<script>")[-1]
    assert not re.search(r"#[0-9a-fA-F]{6}\b", script)


# ---------------------------------------------------------------- needs you


def test_broken_links_group_by_missing_target_with_five_referrers_and_a_fold(repo: Path) -> None:
    root, planted = tally(repo, 3, targets=2)
    html = render(repo, root)
    for target, refs in planted["missing"].items():
        word = "question" if target.startswith("Q-") else "decision"
        assert f"<b>{target}</b> is a {word} that does not exist, referenced by {len(refs)} records (" in html
        assert f"<summary>Show the other {len(refs) - 5} for {target}</summary>" in html
        assert f'<span class="mut small">and {len(refs) - 5} more</span>' in html
    row = re.search(r'<li class="row">.*?</li>', html, re.S)
    assert row and row.group(0).count("data-id=") == 1 + 5 + (len(max(planted["missing"].values(), key=len)) - 5)
    assert 'data-copy="/loom:loom-decide"' in row.group(0)


def test_failing_evidence_gets_a_card_with_the_close_command(repo: Path) -> None:
    root, planted = tally(repo, 1, failing=1)
    html = render(repo, root)
    (bead,) = planted["failing"]
    assert ": the acceptance command fails" in html
    assert f'data-copy="/loom:loom-close {bead}" aria-label="Copy /loom:loom-close {bead}"' in html


def test_needs_line_counts_missing_records_references_and_failing_evidence(repo: Path) -> None:
    root, planted = tally(repo, 2, targets=2, failing=1)
    html = render(repo, root)
    refs = sum(len(v) for v in planted["missing"].values())
    line = re.search(r'<p class="lead" id="needline">(.*?)</p>', html)
    assert line and line.group(1) == (
        f"<b>3 things need you:</b> 2 missing records ({refs} references), 1 failing evidence."
    )


def test_nothing_needs_you_on_a_clean_project(repo: Path) -> None:
    html = page(repo, targets=0, failing=0)
    assert '<p class="lead" id="needline">Nothing needs you right now.</p>' in html
    assert 'class="need"' not in html.replace('class="need quiet"', "")


def test_also_open_not_urgent_holds_waiting_uncited_and_unanswered(repo: Path) -> None:
    root, planted = tally(repo, 1)
    html = render(repo, root)
    fold = re.search(
        r'<details class="need quiet"><summary>Also open, not urgent: (.*?)</summary>(.*?)</details>', html, re.S
    )
    assert fold
    waiting = len(set(planted["waiting"]) - {r for v in planted["missing"].values() for r in v})
    assert f"{waiting} requirements wait for a work package" in fold.group(1)
    assert "3 decisions nobody cites" in fold.group(1) and "1 question without a decision" in fold.group(1)
    assert 'data-copy="/loom:work-packages"' in fold.group(2)


def test_copy_buttons_never_sit_inside_a_summary(repo: Path) -> None:
    html = page(repo, 3)
    for inner in re.findall(r"<summary\b[^>]*>(.*?)</summary>", html, re.S):
        assert "<button" not in inner and "data-copy" not in inner, inner


def test_more_missing_targets_than_three_fold_into_one_line(repo: Path) -> None:
    html = page(repo, 4, targets=8)
    shown = re.search(r'<ul class="rows" id="rows-missing">(.*?)</ul>', html, re.S)
    assert shown and shown.group(1).count('<li class="row">') == 3
    assert "<summary>Show 5 more missing records</summary>" in html


# ---------------------------------------------------------------- counts since the last report


def test_new_since_marks_and_deltas_from_a_previous_counts_file(repo: Path) -> None:
    root, planted = tally(repo, 3, targets=2, failing=1)
    data = trace.as_dict(trace.build(repo, root))
    before = report.counts_record(data, "2026-12-10T08:00:00Z")
    target, refs = next(iter(planted["missing"].items()))
    before["needs"] = [k for k in before["needs"] if k not in {f"{target}|{refs[0]}", f"{target}|{refs[1]}"}]
    before["needs"] = [k for k in before["needs"] if not k.startswith("fail|")]
    before["states"] = {
        **before["states"],
        "done": before["states"]["done"] - 2,
        "waiting": before["states"]["waiting"] + 2,
    }
    html = render(repo, root, before)
    assert '<span class="new">2 new since 2026-12-10</span>' in html
    assert '<span class="new">new since 2026-12-10</span>' in html, "the failing record is new"
    assert re.search(r'data-state="done"[^>]*>.*?<span class="delta">\+2</span>', html)
    assert re.search(r'data-state="waiting"[^>]*>.*?<span class="delta">−2</span>', html)
    assert "Since the last report on 2026-12-10: +2 done, −2 waiting." in html


def test_first_report_shows_no_delta_and_no_new_mark(repo: Path) -> None:
    html = page(repo, 2)
    assert 'class="delta"' not in html and 'class="new"' not in html
    assert "First report: the next one shows what changed since this one." in html


@pytest.mark.parametrize("text", [None, "", "{", "[]", '{"states": 3}', '{"states": {"done": "x"}}'])
def test_read_counts_ignores_a_missing_or_unreadable_file(tmp_path: Path, text: str | None) -> None:
    path = tmp_path / ".trace-counts.json"
    if text is not None:
        path.write_text(text)
    assert report.read_counts(path) is None


def test_write_trace_html_stores_the_counts_beside_the_page(repo: Path) -> None:
    tally(repo, 1)
    assert loom.main(["trace", "--html"]) == 0
    stored = json.loads((repo / "loom" / "reports" / ".trace-counts.json").read_text())
    assert set(stored) == {"generated", "states", "needs"} and sum(stored["states"].values()) == 21
    first = (repo / "loom" / "reports" / "TRACE.html").read_text()
    assert "First report" in first
    assert loom.main(["trace", "--html"]) == 0
    second = (repo / "loom" / "reports" / "TRACE.html").read_text()
    assert f"Since the last report on {stored['generated'][:10]}: no change." in second


def test_json_output_writes_no_counts_file(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tally(repo, 1)
    assert loom.main(["trace", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"counts", "matrix", "loose_ends", "friction", "states"} <= set(data)
    assert not (repo / "loom" / "reports" / ".trace-counts.json").exists()


# ---------------------------------------------------------------- where the requirements are


@pytest.mark.parametrize(("scale", "strip"), [(1, True), (10, False)])
def test_strip_up_to_sixty_requirements_and_the_segmented_bar_above(repo: Path, scale: int, strip: bool) -> None:
    html = page(repo, scale)
    assert ('<nav class="strip"' in html) is strip
    assert ('<div class="segbar" role="img"' in html) is not strip
    if strip:
        assert re.sub(r"<script\b.*?</script>", "", html, flags=re.S).count("data-strip") == 21


def test_state_counts_partition_the_requirements_in_bar_counts_and_table(repo: Path) -> None:
    html = page(repo, 10)
    counts = {
        k: int(n)
        for k, n in re.findall(r'<button type="button" class="cnt" data-state="(\w+)"[^>]*>.*?<b>(\d+)</b>', html)
    }
    assert list(counts) == list(trace.STATES) and sum(counts.values()) == 210
    bar = {k: int(n) for k, n in re.findall(r'<span class="s-(\w+)" style="--n:(\d+)"', html)}
    assert bar == {k: n for k, n in counts.items() if n}
    rows = re.findall(r'<tr id="r-[^"]+" data-state="(\w+)"', html)
    assert {k: rows.count(k) for k in counts} == counts


# ---------------------------------------------------------------- flow


def test_flow_blocks_carry_counts_and_filter_keys(repo: Path) -> None:
    html = page(repo, 3)
    svg = re.search(r'<svg id="sankey" role="img" aria-labelledby="sankey-cap"[^>]*>(.*?)</svg>', html, re.S)
    assert svg
    keys = set(re.findall(r'data-flow="([^"]+)"', svg.group(1)))
    assert {"q-answered", "d-cited", "state:done", "wp-pass"} <= keys and "q-open" not in keys
    assert re.search(
        r'data-tip="Requirements · done: \d+ of 63\. Select to list the requirements in the table\."', svg.group(1)
    )
    assert re.search(
        r'class="band" d="[^"]+" style="fill:var\(--\w[\w-]*\)" '
        r'data-tip="\d+ of \d+ questions \(answered\) → \d+ of \d+ decisions',
        svg.group(1),
    )
    pick = re.search(r'<select id="flow-pick">(.*?)</select>', html, re.S)
    assert pick and '<option value="">Rows not done (default)</option>' in pick.group(1)
    assert set(re.findall(r'<option value="([^"]+)"', pick.group(1))) == keys


def test_every_requirement_row_lists_its_flow_keys(repo: Path) -> None:
    root, _planted = tally(repo, 1)
    html = render(repo, root)
    keys = flow.filter_keys(trace.build(repo, root))
    for req, row_keys in keys.items():
        (state,) = [k.removeprefix("state:") for k in row_keys if k.startswith("state:")]
        assert f'<tr id="r-{req}" data-state="{state}" data-keys="{" ".join(row_keys)}"' in html


# ---------------------------------------------------------------- requirements table


def test_table_shows_rows_not_done_first_and_hides_done_rows(repo: Path) -> None:
    html = page(repo, 2)
    rows = re.findall(r'<tr id="r-[^"]+" data-state="(\w+)" data-keys="[^"]*"( hidden)?>', html)
    order = [s for s, _h in rows]
    weight = ["broken", "progress", "waiting", "deferred", "done"]
    assert order == sorted(order, key=weight.index)
    assert all(bool(h) == (s == "done") for s, h in rows)
    assert re.search(r'<caption id="mx-cap">Requirements not done yet: \d+ of 42\.</caption>', html)


@pytest.mark.parametrize(
    ("ups", "beads", "deferred", "edges"),
    [
        (["SC-1", "D-001"], ["tally-1"], False, [("SC-1", "linked"), ("D-001", "linked"), ("tally-1", "linked")]),
        (["SC-1", "D-330"], [], False, [("SC-1", "linked"), ("D-330", "missing"), (None, "expected")]),
        (["SC-1"], [], True, [("SC-1", "linked"), (None, "expected")]),
        (["A-1", "A-2", "A-3", "A-4"], ["b-1", "b-2", "b-3", "b-4"], False, None),
        (
            ["SC-1", "A-1", "A-2", "D-330"],
            ["b-1"],
            False,
            [("SC-1", "linked"), ("A-1", "linked"), ("D-330", "missing"), ("b-1", "linked")],
        ),
        (
            ["A-1", "D-404", "A-2", "A-3", "D-330"],
            [],
            False,
            [("A-1", "linked"), ("D-404", "missing"), ("D-330", "missing"), (None, "expected")],
        ),
    ],
)
def test_mini_graph_edges_solid_dashed_red_and_dashed_grey(
    ups: list, beads: list, deferred: bool, edges: list | None
) -> None:
    known = {"SC-1", "D-001", "A-1", "A-2", "A-3", "A-4"}
    got = report.mini_edges(ups, beads, known)
    if edges is None:
        assert len(got) == 6, "three sources and three work packages, then +n more"
        return
    assert [(e[0] if e[0] != "REQ" else e[1], e[2]) for e in got] == edges
    svg = report.mini_svg("REQ-OUT-01", ups, beads, deferred, {i: (2, "t", "done") for i in known | set(beads)})
    assert svg.count('stroke-dasharray="4 3"') == sum(1 for e in edges if e[1] == "missing")
    assert ('stroke-dasharray="3 3"' in svg) is (not beads)
    assert ("deferred</text>" in svg) is (deferred and not beads)


def test_ids_appear_once_per_cell(repo: Path) -> None:
    root, _planted = tally(repo, 1)
    reqs = root / "requirements" / "out.md"
    reqs.write_text(reqs.read_text().replace("- source: SC-1, D-001", "- source: SC-1, D-001, D-001, SC-1", 1))
    html = render(repo, root)
    row = re.search(r'<tr id="r-REQ-OUT-01".*?</tr>', html, re.S)
    assert row
    for cell in re.findall(r"<td>(.*?)</td>", row.group(0), re.S):
        ids = re.findall(r'data-id="([^"]+)"', cell)
        assert len(ids) == len(set(ids)), cell


# ---------------------------------------------------------------- structure and keyboard


@pytest.mark.parametrize("scale", [1, 10])
def test_ids_are_unique(repo: Path, scale: int) -> None:
    html = page(repo, scale)
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})


@pytest.mark.parametrize("scale", [1, 10])
def test_nothing_focusable_inside_role_img(repo: Path, scale: int) -> None:
    html = page(repo, scale)
    assert html.count('role="img"') >= 8
    assert audit(html).in_img == []


def test_tab_stops_are_bounded_and_do_not_grow_with_the_data(repo: Path) -> None:
    """29 before the page script runs, at 63 and at 630 requirements.

    Frame 5 (skip, Metrics, Auto, Light, Dark). Needs you 9: two targets x (chips, fold, Copy),
    the failing record (chips, Copy), the quiet fold. State counts 5, the flow select 1. Lineage 5:
    record input, Show chain, two views, the drawing's scroll region (the chain list joins when the
    script draws it). The lead-time toggle 1. Table 3: filter, scroll region, its chips.
    """
    assert len(audit(page(repo, 3)).stops) == len(audit(page(repo, 30)).stops)
    assert len(audit(page(repo, 30)).stops) == 29
    many = audit(page(repo, 30, targets=12, failing=6)).stops
    assert len(many) == 29 - 8 + (3 * 3 + 1) + (3 * 2 + 1), "three rows per card, then one fold"


def test_lineage_views_are_drawn_on_request(repo: Path) -> None:
    root, planted = tally(repo, 3)
    html = render(repo, root)
    lin = re.search(r'<svg id="lin-svg" role="img" aria-labelledby="lin-cap"></svg>', html)
    assert lin, "the lineage drawing is empty until the page script draws the chosen view"
    assert 'data-view="one" aria-pressed="true">One record</button>' in html
    assert 'data-view="all" aria-pressed="false">All records</button>' in html
    data = island(html)
    assert data["focus"] == trace.missing_targets(trace.build(repo, root))[0]["refs"][0]
    total = 6 + planted["questions"] + planted["decisions"] + planted["requirements"] + planted["beads"]
    assert len(data["records"]) == total
    assert set(data["missing"]) == set(planted["missing"])
    assert "hive" not in html.lower()


def test_lead_times_open_first_fold_beyond_fifteen_and_slowest_ten(repo: Path) -> None:
    html = page(repo, 4)
    listed = re.search(r'<ul class="lt" id="open-list"[^>]*>(.*?)</ul>', html, re.S)
    assert listed
    items = re.findall(r"<li( hidden data-fold)? data-tip=", listed.group(1))
    assert len(items) > 15 and [bool(h) for h in items] == [False] * 15 + [True] * (len(items) - 15)
    assert f'aria-expanded="false" data-all="Show all {len(items)} open"' in html
    assert f">Show all {len(items)} open</button>" in html
    slow = re.search(r'<ul class="lt" id="slow-list"[^>]*>(.*?)</ul>', html, re.S)
    assert slow and slow.group(1).count("<li") == 10
    days = [int(d) for d in re.findall(r"<div>(\d+) days · done</div>", slow.group(1))]
    assert days == sorted(days, reverse=True)


def test_empty_project_renders_without_charts(repo: Path) -> None:
    shutil.rmtree(repo / "loom")
    (repo / "loom").mkdir()
    html = render(repo, repo / "loom")
    assert "No requirements yet." in html and '<svg id="sankey"' not in html
    assert "No requirement is done yet." in html
    assert audit(html).in_img == []


def test_page_script_escapes_closing_tags_in_the_data_island(repo: Path) -> None:
    root, _planted = tally(repo, 1)
    reqs = root / "requirements" / "out.md"
    reqs.write_text(reqs.read_text().replace("a single file prints as one JSON object", "</script><b>x", 1))
    html = render(repo, root)
    island(html)
    assert "&lt;/script&gt;&lt;b&gt;x" in html
