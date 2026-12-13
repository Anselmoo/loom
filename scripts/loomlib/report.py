"""POC — not production code, may be deleted.

Fills assets/report-template.html with the trace data and writes <root>/reports/TRACE.html.
The page inlines assets/loom.css and the Selvedge sprite assets/loom-art.svg; its lineage
graph is plain SVG drawn by the page's own script. It loads nothing from the network.
"""

from __future__ import annotations

import json
from pathlib import Path

from .common import now

ASSETS = Path(__file__).resolve().parents[2] / "assets"
TEMPLATE = ASSETS / "report-template.html"
SLOT = "/*LOOM_DATA*/null"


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
