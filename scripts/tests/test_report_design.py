"""Reports in the loom design (REQ-REPORT-01/02/04; D-009, D-018, D-021).

TRACE.html follows each success criterion, carries the flow views drawn by its own script,
and every generated page (TRACE, QUESTIONS, MORNING) uses loom.css tokens only and closes the
open points of assets/design/A11Y-AUDIT.md and the priorities of assets/design/CRITIQUE.md.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import SCRIPT, loom

from loomlib import metrics_page

ASSETS = SCRIPT.parent.parent / "assets"
NETWORK = re.compile(r"""(src|href)\s*=\s*["']https?:|\bfetch\s*\(|\bimport\s*\(|@import""")


def trace_page(repo: Path) -> str:
    assert loom.main(["trace", "--html"]) == 0
    return (repo / "loom" / "reports" / "TRACE.html").read_text()


def page_data(html: str) -> dict:
    match = re.search(r"const DATA = (\{.*?\});\n", html, re.S)
    assert match
    return json.loads(match.group(1))


def own_css(template: str) -> str:
    """The page's own CSS: everything in <style> except the inlined loom.css."""
    style = re.search(r"<style>(.*?)</style>", template, re.S)
    assert style
    return style.group(1).replace("/*LOOM_CSS*/", "")


def test_trace_html_flow_one_chain_per_success_criterion(repo: Path) -> None:
    """SC -> Q -> D -> REQ -> bead -> evidence, first missing link marked."""
    data = page_data(trace_page(repo))
    chains = {c["sc"]: c for c in data["flow"]["chains"]}
    assert set(chains) == {"SC-1"}
    steps = {s["stage"]: s for s in chains["SC-1"]["steps"]}
    assert steps["Questions"]["ids"] == ["Q-01"] and steps["Decisions"]["ids"] == ["D-001"]
    assert steps["Requirements"]["ids"] == ["REQ-IO-01", "REQ-IO-02"]
    assert chains["SC-1"]["first_missing"] == 4  # no passing evidence yet: the evidence step is next


def test_trace_matrix_lists_each_id_once_per_cell(repo: Path) -> None:
    """A source line that names D-001 twice still shows one D-001 chip, in first-seen order."""
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(
        reqs.read_text().replace(
            "- source: SC-1, Q-01\n", "- source: SC-1, D-001, Q-01, D-001 (tally header), SC-1\n", 1
        )
    )
    rows = {r["req"]: r for r in page_data(trace_page(repo))["matrix"]}
    assert rows["REQ-IO-01"]["source"] == ["SC-1", "D-001", "Q-01"]
    assert rows["REQ-IO-01"]["decisions"] == ["D-001"]


def test_trace_html_flow_view_sankey_timeline_and_lineage(repo: Path) -> None:
    """SVG Sankey and timeline from loom.py, the lineage graph drawn by the page itself, offline."""
    html = trace_page(repo)
    data = page_data(html)
    assert data["flow"]["sankey"].startswith("<svg") and "Sankey" in data["flow"]["sankey"]
    assert data["flow"]["timeline"].startswith("<svg")
    assert {n["id"] for n in data["flow"]["lineage"]["nodes"]} >= {"SC-1", "Q-01", "D-001", "REQ-IO-01", "tl-b1n.1"}
    assert "function drawLineage" in html and "d3." not in html, "the lineage graph needs no library"
    assert not (ASSETS / "vendor").exists(), "loom ships no vendored code"
    assert not NETWORK.search(html), "the page loads something from the network"


@pytest.mark.parametrize("template", ["report-template.html", "review-page.html"])
def test_page_design_tokens_only_and_a11y_floor(template: str) -> None:
    """D-018 and A11Y-AUDIT open points #6, #10: tokens only, 12 px floor, 44 px coarse targets."""
    text = (ASSETS / template).read_text()
    css = own_css(text)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css), "a colour outside loom.css tokens"
    sizes = [
        float(s)
        for s in re.findall(r"(?<![\w-])(\d+(?:\.\d+)?)px\s+var\(--(?:font|mono)\)|font-size:\s*(\d+(?:\.\d+)?)px", css)
        for s in s
        if s
    ]
    assert sizes and min(sizes) >= 12, f"text below the 12 px floor: {min(sizes)}"
    assert re.search(r"@media \(pointer:coarse\)\{[^}]*min-height:44px", css)
    script = text.split("<script>")[-1]
    assert not re.search(r"#[0-9a-fA-F]{6}\b", script), "a colour outside loom.css tokens in the script"


def generated_pages(repo: Path) -> dict[str, str]:
    brief = repo / "loom" / "BRIEF.md"
    brief.write_text(brief.read_text() + "".join(f"- Q-{n}: Question {n}? — default: yes\n" for n in range(10, 16)))
    (repo / "loom" / "decisions" / "D-002.md").write_text(
        "## D-002 — 2026-12-12\n- decision: read xlsx\n- answers: Q-10\n- door: two-way\n- mode: provisional (agent)\n"
    )
    loom.main(["questions", "--force"])
    loom.main(["morning"])
    reports = repo / "loom" / "reports"
    return {
        "trace": trace_page(repo),
        "questions": (reports / "QUESTIONS.html").read_text(),
        "morning": (reports / "MORNING.html").read_text(),
    }


def test_page_design_every_generated_page(repo: Path) -> None:
    """D-018 + A11Y-AUDIT #12, #13 + CRITIQUE: shared look, toggle, Selvedge art, live region, lang."""
    for name, html in generated_pages(repo).items():
        assert '<html lang="en">' in html, name
        assert 'role="status"' in html and 'aria-live="polite"' in html, name  # copy and choice feedback
        assert 'data-t="auto"' in html and 'data-t="dark"' in html and "loom-theme" in html, name
        assert '<symbol id="loom-header"' in html and '<use href="#loom-header"/>' in html, name
        assert '<use href="#loom-footer"/>' in html, name
        assert "--take:light-dark(" in html, name  # loom.css inlined
        assert not NETWORK.search(html), name
        assert not re.search(r"<nav[^>]*>(?:(?!</nav>).)*<h[1-6]", html, re.S), f"{name}: headings inside nav"


def test_page_design_critique_priorities(repo: Path) -> None:
    pages = generated_pages(repo)
    trace = pages["trace"]
    # 1 plain names before codes: stage tiles in words, requirement title before its id
    for stage in ("Goals &amp; questions", "Decisions", "Requirements", "Work packages", "Evidence"):
        assert stage in trace or stage.replace("&amp;", "&") in trace
    assert "<b>${esc(r.title)}</b><br><code" in trace
    # 4 "Needs you" vs "Status", one rule for bars (no bar when nothing is expected)
    assert "<h2>Needs you</h2>" in trace and "<h2>Status</h2>" in trace and "none expected" in trace
    review = pages["questions"]
    # 2 two-layer proposals: plain change first, exact wording folded
    assert (
        review.index("What does this mean?") < review.index("Exact wording")
        and "<details><summary>Exact wording" in review
    )
    # 3 layout: captions outside the drawings, chain labels shortened, Sankey labels on two rows
    assert "<figcaption>" in review and "s.ids.slice(0, 2)" in trace
    # 5 button weights: accept-all filled, reset quiet with a confirm, copy disabled until a choice
    assert "#all{background:var(--take)" in review.replace("\n", "").replace(" ", "")
    assert 'confirm("Clear every choice?")' in review and '<button id="copy" disabled>' in review


ROVE = re.compile(r"(?:function rove\s*\(|const rove\s*=)")
BUTTON_FLOOR = re.compile(r"(?<![\w-])button\{min-height:24px;min-width:24px\}")
ROVE_KEYS = ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End")
COARSE = re.compile(r"@media \(pointer:coarse\)\{[^}]*min-height:44px")


def tally_metrics_page() -> str:
    """METRICS.html for a small tally run: two commits, one bead, two pins; no git needed."""
    split = dict.fromkeys(("code", "tests", "prose", "records"), 0)
    data = {
        "run": {"code": 4, "tests": 2},
        "commits": [
            {
                "sha": "a1",
                "at": "2026-12-13T10:10:00Z",
                "subject": "feat: count tallies",
                "split": {**split, "code": 4},
            },
            {"sha": "a2", "at": "2026-12-13T10:20:00Z", "subject": "test: tallies", "split": {**split, "tests": 2}},
        ],
        "beads": [
            {
                "id": "tl-1",
                "claim": "2026-12-13T10:00:00Z",
                "close": "2026-12-13T10:30:00Z",
                "park": None,
                "lead": 10,
                "closes": 1,
                "off_scope": [],
                "verdict": "PASS",
                "lines": {"code": 4, "tests": 2},
            }
        ],
        "pins": [
            {"kind": "close", "at": "2026-12-13T10:30:00Z", "bead": "tl-1", "text": "tl-1 closed"},
            {"kind": "friction", "at": "2026-12-13T10:35:00Z", "bead": "", "text": "a slow tally"},
        ],
    }
    return metrics_page.render(Path("tally"), Path("loom"), data)


def test_metrics_page_charts_are_images_with_no_focusable_children() -> None:
    """Points and pins are mouse-only; each chart is role=img with a one-sentence summary of its data."""
    page = tally_metrics_page()
    items = re.findall(r'<(?:circle class="pt"|g class="pin")[^>]*>', page)
    assert len(items) == 4
    assert not any("tabindex" in tag for tag in items), items
    svgs = re.findall(r'<svg viewBox[^>]*aria-describedby="([^"]+)"[^>]*>', page)
    assert svgs == ["data-commits", "data-beads", "data-events"]
    for tag in re.findall(r"<svg viewBox[^>]*>", page):
        assert 'role="img"' in tag, tag
        svg = page[page.index(tag) : page.index("</svg>", page.index(tag))]
        assert "tabindex" not in svg, "a role=img chart contains a focusable child"
    assert 'aria-label="Cumulative added lines over 2 commits: code 4, tests 2, prose 0, records 0."' in page
    assert 'aria-label="1 bead from claim to close, 1 closed."' in page
    assert 'aria-label="2 events on the time axis: close 1, friction 1."' in page
    script = page.split("<script>")[-1]
    assert not ROVE.search(script) and '"focus"' not in script, "tooltips stay mouse-only"
    tip = re.search(r'<div id="tip"[^>]*>', page)
    assert tip and "role=" not in tip.group(0)


def test_metrics_page_ids_are_unique_and_patterns_defined_once() -> None:
    """Both charts fill from one hidden set of <pattern> defs; no id appears twice on the page."""
    page = tally_metrics_page()
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1)
    assert page.count('<pattern id="p-code"') == 1 and page.count('<pattern id="p-lead"') == 1
    assert re.search(r'<svg class="defs" width="0" height="0" aria-hidden="true"[^>]*><defs><pattern', page)
    assert 'fill="url(#p-code)"' in page and 'fill="url(#p-lead)"' in page


def test_metrics_page_data_tables_are_the_keyboard_route() -> None:
    """Each Data disclosure says its row count; tables carry a caption, column scopes and a labelled scroll stop."""
    page = tally_metrics_page()
    for ident, summary, caption, rows in (
        ("data-commits", "Data: 2 commits", "Added lines per commit", 2),
        ("data-beads", "Data: 1 bead", "Beads from claim to close", 1),
        ("data-events", "Data: 2 events", "Events on the time axis", 2),
    ):
        block = re.search(rf'<details id="{ident}"><summary>{summary}</summary>(.*?)</details>', page, re.S)
        assert block, ident
        body = block.group(1)
        assert body.startswith(f'<div class="scroll" role="region" tabindex="0" aria-label="{caption}"><table>')
        assert f"<caption>{caption}</caption>" in body
        assert "<th>" not in body and '<th scope="col">' in body
        assert body.count("<tr>") == rows + 1, ident
    assert page.count('tabindex="0"') == 3, "the three scroll regions are the only tab stops besides buttons"


@pytest.mark.parametrize(("n", "said"), [(0, "0 commits"), (1, "1 commit"), (2, "2 commits")])
def test_metrics_count_word_at_zero_one_and_two(n: int, said: str) -> None:
    """The count word is plural at 0 and from 2 up, singular only at 1."""
    assert metrics_page._count(n, "commit") == said  # noqa: SLF001 - the helper behind every count label


def test_metrics_page_empty_run_says_zero_rows() -> None:
    """With nothing recorded, each Data disclosure says 0 and holds a table with only its header row."""
    page = metrics_page.render(Path("tally"), Path("loom"), {"run": {}, "commits": [], "beads": [], "pins": []})
    for ident, summary in (
        ("data-commits", "Data: 0 commits"),
        ("data-beads", "Data: 0 beads"),
        ("data-events", "Data: 0 events"),
    ):
        block = re.search(rf'<details id="{ident}"><summary>{summary}</summary>(.*?)</details>', page, re.S)
        assert block and block.group(1).count("<tr>") == 1, ident
    assert "aria-describedby" not in page, "no chart is drawn, so nothing points at a table"


def test_metrics_page_buttons_at_least_24px() -> None:
    """WCAG 2.5.8: theme and filter buttons are at least 24x24 px; 44 px on coarse pointers."""
    css = re.search(r"<style>(.*?)</style>", tally_metrics_page(), re.S)
    assert css
    assert BUTTON_FLOOR.search(css.group(1))
    assert COARSE.search(css.group(1))


def test_trace_template_one_tab_stop_per_widget() -> None:
    """Lineage nodes and strip squares rove behind one tab stop each; arrow keys move between them."""
    text = (ASSETS / "report-template.html").read_text()
    script = text.split("<script>")[-1]
    assert ROVE.search(script)
    assert re.search(r"tabindex:\s*-1", script), "lineage nodes start out of the tab order"
    assert not re.search(r"tabindex:\s*0", script)
    assert '<a tabindex="-1" href="#r-' in script, "strip squares start out of the tab order"
    assert re.search(r"rove\(\s*svg\b", script) and re.search(r"rove\(\s*strip\b", script)
    for key in ROVE_KEYS:
        assert key in script, key
    dag = re.search(r'<svg id="dag"[^>]*>', text)
    assert dag and "tabindex" not in dag.group(0), "the lineage svg is no extra tab stop"
    assert "arrow keys" in dag.group(0) and "Tab to a record" not in text
    strip = re.search(r'<nav class="strip" id="strip"[^>]*>', text)
    assert strip and "arrow keys" in strip.group(0)


def test_trace_template_rove_adds_no_listener_that_makes_the_box_focusable() -> None:
    """Chrome makes a bare <svg> with a focusin listener a tab stop; rove listens for focus on the items."""
    script = (ASSETS / "report-template.html").read_text().split("<script>")[-1]
    rove = re.search(r"function rove\(.*?\n}\n", script, re.S)
    assert rove
    assert "focusin" not in rove.group(0) and "focusout" not in rove.group(0)
    assert re.search(r'items\.forEach\(el => el\.addEventListener\("focus"', rove.group(0))


def test_trace_template_strip_leaves_enter_to_the_link() -> None:
    """Strip links keep the browser's Enter (Shift+Enter opens a new window); rove adds only Space."""
    script = (ASSETS / "report-template.html").read_text().split("<script>")[-1]
    assert re.search(r"function rove\(box, items, onEnter, keys = \[\"Enter\", \" \"\]\)", script)
    assert re.search(r"onEnter && keys\.includes\(e\.key\)", script)
    assert 'rove(strip, [...strip.querySelectorAll("a")], a => a.click(), [" "]);' in script
    assert "rove(svg, nodes, g => show(L.nodes[nodes.indexOf(g)]));" in script, "lineage keeps Enter and Space"


def test_trace_template_rove_leaves_modified_keys_to_the_browser() -> None:
    """Alt, Ctrl and Meta with any key stay with the browser; Shift does only for arrows, Home and End.

    Shift+Enter and Shift+Space still activate the item, as they click a native button.
    """
    script = (ASSETS / "report-template.html").read_text().split("<script>")[-1]
    rove = re.search(r"function rove\(.*?\n}\n", script, re.S)
    assert rove
    body = rove.group(0)
    enter = body.index("onEnter(e.target)")
    for mod in ("altKey", "ctrlKey", "metaKey"):
        assert -1 < body.find(f"e.{mod}") < enter, mod
    assert body.find("e.shiftKey") > enter, "Shift is checked only after Enter/Space were handled"


def test_trace_template_copy_button_outside_summary() -> None:
    """No interactive element inside <summary>: the Copy button sits next to the details, not in it."""
    script = (ASSETS / "report-template.html").read_text().split("<script>")[-1]
    summaries = re.findall(r"<summary>(.*?)</summary>", script, re.S)
    assert summaries
    for inner in summaries:
        assert "cmd(" not in inner and "<button" not in inner, inner
    assert re.search(r"</details>\$\{cmd\(c\)\}</div>", script), "the copy button follows the details"


def test_trace_template_buttons_at_least_24px() -> None:
    """WCAG 2.5.8: theme and Copy buttons are at least 24x24 px; 44 px on coarse pointers."""
    css = own_css((ASSETS / "report-template.html").read_text())
    assert BUTTON_FLOOR.search(css)
    assert COARSE.search(css)
