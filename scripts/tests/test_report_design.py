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
