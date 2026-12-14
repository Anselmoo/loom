"""POC — not production code, may be deleted.

Fills assets/report-template.html with the trace data and writes <root>/reports/TRACE.html.
The page inlines assets/loom.css and the Selvedge sprite assets/loom-art.svg; its lineage
graph is plain SVG drawn by the page's own script. It loads nothing from the network.

`frame` wraps a page in the shared frame of assets/page-frame.html (header and footer art,
top bar with the page switch and the colour-mode toggle, meta line, footer line). METRICS uses
it; TRACE keeps its own layout until it moves into the frame.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .common import now

ASSETS = Path(__file__).resolve().parents[2] / "assets"
TEMPLATE = ASSETS / "report-template.html"
SLOT = "/*LOOM_DATA*/null"
FRAME = ASSETS / "page-frame.html"
# The page switch in the frame's top bar: (key, label, file in the same reports folder).
PAGES = (("trace", "Trace", "TRACE.html"), ("metrics", "Metrics", "METRICS.html"))
FRAME_SLOT = re.compile(r"<!--([A-Z][A-Z0-9_]*)-->|/\*([A-Z][A-Z0-9_]*)\*/")
# The cropped Selvedge hero a framed page places below its headline (aria-hidden decoration).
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


def write_trace_html(repo: Path, root: Path, data: dict) -> Path:
    template = TEMPLATE.read_text(encoding="utf-8")
    if SLOT not in template:
        raise RuntimeError(f"{TEMPLATE} has no {SLOT} slot")
    payload = dict(data, generated=now(), repo=repo.name, root=root.relative_to(repo).as_posix())
    text = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    out = root / "reports" / "TRACE.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(inline_assets(template).replace(SLOT, text), encoding="utf-8")
    return out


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
