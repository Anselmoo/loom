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
    """The page script's data island: lineage records, missing ids, the first record and filter labels."""
    match = re.search(r'<script type="application/json" id="trace-data">(.*?)</script>', html, re.S)
    assert match
    return json.loads(match.group(1))


def page_script() -> str:
    return (ASSETS / "report-template.html").read_text().split("<script>")[-1]


def own_css(template: str) -> str:
    """The page's own CSS: everything in <style> except the inlined loom.css."""
    style = re.search(r"<style>(.*?)</style>", template, re.S)
    assert style
    return style.group(1).replace("/*LOOM_CSS*/", "")


def test_trace_html_flow_one_chain_per_success_criterion(repo: Path) -> None:
    """SC -> Q -> D -> REQ -> bead -> evidence, first missing link marked in the drawn chain."""
    html = trace_page(repo)
    chains = re.findall(r'<div class="chain">.*?</svg></div>', html, re.S)
    assert len(chains) == 1
    assert 'aria-label="SC-1, a CSV reads: next step: Evidence"' in chains[0]
    for sample in ("Q-01", "D-001", "REQ-IO-01, REQ-IO-02", "tl-b1n.1, tl-two"):
        assert f'text-anchor="middle">{sample}</text>' in chains[0], sample
    assert chains[0].count(">next step here</text>") == 1  # no passing evidence yet: the evidence step is next


def test_trace_matrix_lists_each_id_once_per_cell(repo: Path) -> None:
    """A source line that names D-001 twice still shows one D-001 chip, in first-seen order."""
    reqs = repo / "loom" / "requirements" / "io.md"
    reqs.write_text(
        reqs.read_text().replace(
            "- source: SC-1, Q-01\n", "- source: SC-1, D-001, Q-01, D-001 (tally header), SC-1\n", 1
        )
    )
    html = trace_page(repo)
    row = re.search(r'<tr id="r-REQ-IO-01".*?</tr>', html, re.S)
    assert row
    cells = re.findall(r"<td>(.*?)</td>", row.group(0), re.S)
    assert [re.findall(r'data-id="([^"]+)"', c) for c in cells if "data-id" in c] == [["SC-1", "D-001", "Q-01"]]


def test_trace_html_flow_view_sankey_lead_times_and_lineage(repo: Path) -> None:
    """The flow and the lead times are drawn by loom.py, the lineage by the page itself, offline."""
    html = trace_page(repo)
    assert re.search(r'<svg id="sankey" role="img" aria-labelledby="sankey-cap" viewBox=', html)
    assert "<h2>How long requirements take</h2>" in html and 'id="open-list"' in html
    ids = {r[0] for r in page_data(html)["records"]}
    assert ids >= {"SC-1", "Q-01", "D-001", "REQ-IO-01", "tl-b1n.1"}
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
    for stage in ("Goals and questions", "Decisions", "Requirements", "Work packages"):
        assert f'<div class="stage"><b>{stage}</b>' in trace, stage
    assert '<th scope="row"><b>Read the header row</b><br><button type="button" class="chip' in trace
    # 4 "Needs you" holds real errors; the rest folds under "Also open, not urgent"; the state overview follows
    assert '<h2 id="h-needs" class="sr-only">Needs you</h2>' in trace
    assert '<details class="need quiet"><summary>Also open, not urgent: ' in trace
    assert trace.index("Also open, not urgent") < trace.index('<h2 id="h-state">Where the requirements are</h2>')
    review = pages["questions"]
    # 2 two-layer proposals: plain change first, exact wording folded
    assert (
        review.index("What does this mean?") < review.index("Exact wording")
        and "<details><summary>Exact wording" in review
    )
    # 3 layout: captions outside the drawings, chain labels shortened, Sankey labels on two rows
    assert "<figcaption>" in review
    assert re.search(r'</svg><figcaption id="sankey-cap">', trace), "the flow caption sits outside the drawing"
    assert 'text-anchor="middle">REQ-IO-01, REQ-IO-02</text>' in trace, "chain labels name two ids, then +n"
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


@pytest.mark.parametrize(("n", "said"), [(0, "0 commits"), (1, "1 commit"), (2, "2 commits")])
def test_metrics_count_word_at_zero_one_and_two(n: int, said: str) -> None:
    """The count word is plural at 0 and from 2 up, singular only at 1."""
    assert metrics_page._count(n, "commit") == said  # noqa: SLF001 - the helper behind every count label


def test_metrics_page_buttons_at_least_24px() -> None:
    """WCAG 2.5.8: theme and filter buttons are at least 24x24 px; 44 px on coarse pointers."""
    css = re.search(r"<style>(.*?)</style>", tally_metrics_page(), re.S)
    assert css
    assert BUTTON_FLOOR.search(css.group(1))
    assert COARSE.search(css.group(1))


def test_trace_template_one_tab_stop_per_widget(repo: Path) -> None:
    """Id chips, strip tiles and table chips rove behind one tab stop per group; arrow keys move inside it."""
    script = page_script()
    assert ROVE.search(script)
    for key in ROVE_KEYS:
        assert key in script, key
    html = trace_page(repo)
    body = re.sub(r"<script\b.*?</script>", "", html, flags=re.S)
    strip = re.search(r'<nav class="strip"[^>]*data-rove>(.*?)</nav>', body, re.S)
    assert strip and "Arrow keys move" in html[html.index('<nav class="strip"') :][:200]
    assert re.findall(r'tabindex="(-?\d)"', strip.group(1)) == ["0", "-1"], "two requirements: one stop"
    table = re.search(r'<tbody id="mx" data-rove>(.*?)</tbody>', body, re.S)
    assert table and table.group(1).count('tabindex="0"') == 1
    lin = re.search(r'<svg id="lin-svg"[^>]*>', body)
    assert lin and "tabindex" not in lin.group(0), "the lineage drawing is no tab stop"


def test_trace_template_rove_adds_no_listener_that_makes_the_box_focusable() -> None:
    """Chrome makes a bare <svg> with a focusin listener a tab stop; rove only sets tabindex on items."""
    rove = re.search(r"function rove\(.*?\n}\n", page_script(), re.S)
    assert rove and "addEventListener" not in rove.group(0)
    assert "document.addEventListener('keydown'" in page_script(), "one key handler for every group"


def test_trace_template_strip_leaves_enter_to_the_link() -> None:
    """Strip tiles are links: the key handler takes arrows, Home and End only, so Enter stays the browser's."""
    keys = re.search(r"const to = \{(.*?)\}\[e\.key\]", page_script())
    assert keys and "Enter" not in keys.group(1) and "' '" not in keys.group(1)
    assert set(re.findall(r"(\w+):", keys.group(1))) == set(ROVE_KEYS)


def test_trace_template_rove_leaves_modified_keys_to_the_browser() -> None:
    """Alt, Ctrl, Meta and Shift with any key stay with the browser."""
    script = page_script()
    handler = script[script.index("document.addEventListener('keydown'") :]
    guard = handler[: handler.index("const items")]
    for mod in ("altKey", "ctrlKey", "metaKey", "shiftKey"):
        assert f"e.{mod}" in guard, mod


def test_trace_template_copy_button_outside_summary(repo: Path) -> None:
    """No interactive element inside <summary>: each Copy button sits beside its row, not in a summary."""
    html = trace_page(repo)
    summaries = re.findall(r"<summary\b[^>]*>(.*?)</summary>", html, re.S)
    assert summaries
    for inner in summaries:
        assert "<button" not in inner and "data-copy" not in inner, inner
    assert '<span class="act"><code class="cmd">/loom:loom-decide</code><button type="button" class="btn"' in html


def test_trace_template_buttons_at_least_24px() -> None:
    """WCAG 2.5.8: theme and Copy buttons are at least 24x24 px; 44 px on coarse pointers."""
    css = own_css((ASSETS / "report-template.html").read_text())
    assert BUTTON_FLOOR.search(css)
    assert COARSE.search(css)
