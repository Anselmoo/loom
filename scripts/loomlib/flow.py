"""POC — not production code, may be deleted.

The flow view of TRACE.html: one chain per success criterion
with the first missing link, a Sankey and a lead-time timeline drawn here as SVG, and the nodes
and edges of the lineage graph that the page draws itself. Colours are loom.css
tokens only.
"""

from __future__ import annotations

import re
from html import escape

from .evidence import after_passes
from .trace import Graph, beads_for, ids_in

STAGES = ("Goals & questions", "Decisions", "Requirements", "Work packages", "Evidence", "Post-mortems")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def sc_chains(g: Graph) -> list[dict]:
    """per SC, the records at each stage and the first stage that is still empty."""
    chains = []
    for sc in g.sc:
        reqs = sorted(r for r, req in g.reqs.items() if sc in ids_in(req.get("source", "")))
        questions = sorted({q for r in reqs for q in ids_in(g.reqs[r].get("source", "")) if q.startswith("Q-")})
        decisions = sorted(
            {d for d, dec in g.decisions.items() if set(ids_in(dec.get("answers", ""))) & set(questions)}
            | {d for r in reqs for d in ids_in(g.reqs[r].get("source", "")) if d.startswith("D-")}
        )
        beads = sorted({b for r in reqs for b in beads_for(g, r)})
        passing = [b for b in beads if after_passes(g.evidence.get(b))]
        steps = [
            {
                "stage": "Questions",
                "ids": questions,
                "done": all(any(q in ids_in(g.decisions[d].get("answers", "")) for d in decisions) for q in questions),
            },
            {"stage": "Decisions", "ids": decisions, "done": bool(decisions) or not questions},
            {"stage": "Requirements", "ids": reqs, "done": bool(reqs)},
            {"stage": "Work packages", "ids": beads, "done": bool(beads) and len(beads) >= len(reqs)},
            {"stage": "Evidence", "ids": passing, "done": bool(beads) and len(passing) == len(beads)},
        ]
        first = next((i for i, s in enumerate(steps) if not s["done"]), None)
        chains.append({"sc": sc, "steps": steps, "first_missing": first})
    return chains


def stage_counts(g: Graph) -> list[tuple[str, int, int]]:
    """(stage, done, expected) for the Sankey and the stage tiles."""
    answered = {q for dec in g.decisions.values() for q in ids_in(dec.get("answers", ""))}
    cited = {d for req in g.reqs.values() for d in ids_in(req.get("source", "")) if d.startswith("D-")}
    with_bead = [r for r in g.reqs if beads_for(g, r)]
    passing = [b for b in g.beads if after_passes(g.evidence.get(b))]
    return [
        ("Goals & questions", len([q for q in g.questions if q in answered]), len(g.questions)),
        ("Decisions", len([d for d in g.decisions if d in cited]), len(g.decisions)),
        ("Requirements", len(with_bead), len(g.reqs)),
        ("Work packages", len(passing), len(g.beads)),
        ("Evidence", len(passing), len(g.evidence)),
        ("Post-mortems", len([p for p in g.pms.values() if p.get("change")]), len(g.pms)),
    ]


def sankey_svg(g: Graph) -> str:
    """Records flowing from stage to stage; band width is the number that moved on."""
    counts = stage_counts(g)
    width, height, col = 760, 300, 18
    step = (width - col) / (len(counts) - 1)
    top = max(max(c[2] for c in counts), 1)
    scale = (height - 70) / top
    parts = []
    for i, (name, done, total) in enumerate(counts):
        x = i * step
        h_total, h_done = max(total * scale, 2), done * scale
        parts.append(f'<rect x="{x:.0f}" y="44" width="{col}" height="{h_total:.0f}" rx="3" style="fill:var(--open)"/>')
        parts.append(f'<rect x="{x:.0f}" y="44" width="{col}" height="{h_done:.0f}" rx="3" style="fill:var(--take)"/>')
        anchor = "start" if i == 0 else "end" if i == len(counts) - 1 else "middle"
        tx = x if i == 0 else x + col if i == len(counts) - 1 else x + col / 2
        parts.append(
            f'<text x="{tx:.0f}" y="{14 if i % 2 == 0 else 32}" text-anchor="{anchor}">'
            f"{escape(name)} · {done} of {total}</text>"
        )
        if i < len(counts) - 1:
            nx, flow = (i + 1) * step, min(done, counts[i + 1][2]) * scale
            if flow > 0:
                parts.append(
                    f'<path d="M{x + col:.0f},44 C{x + step / 2:.0f},44 {x + step / 2:.0f},44 {nx:.0f},44 '
                    f"L{nx:.0f},{44 + flow:.0f} C{x + step / 2:.0f},{44 + flow:.0f} {x + step / 2:.0f},{44 + flow:.0f} "
                    f'{x + col:.0f},{44 + flow:.0f} Z" style="fill:var(--take);opacity:.25">'
                    f"<title>{done} from {escape(name)} moved on</title></path>"
                )
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Sankey: records flowing from goals to '
        f'post-mortems">{"".join(parts)}</svg>'
    )


def timeline_svg(g: Graph) -> str:
    """Lead time per requirement: from its earliest decision date to passing evidence."""
    rows = []
    for req_id, req in sorted(g.reqs.items()):
        source = ids_in(req.get("source", ""))
        decided = [d for d in source if d in g.decisions] + [
            d for d, dec in g.decisions.items() if set(ids_in(dec.get("answers", ""))) & set(source)
        ]
        dates = [DATE.search(g.decisions[d].get("title", "")) for d in decided]
        start = min((m.group(0) for m in dates if m), default=None)
        ends = [
            str(g.evidence[b]["after"].get("at", ""))[:10]
            for b in beads_for(g, req_id)
            if after_passes(g.evidence.get(b))
        ]
        rows.append((req_id, start, max(ends) if ends else None))
    known = sorted({d for _, s, e in rows for d in (s, e) if d})
    if not known:
        return '<p class="mut">No dated decisions yet.</p>'
    first, last = known[0], known[-1]
    from datetime import date

    span = max((date.fromisoformat(last) - date.fromisoformat(first)).days, 1)
    width, row = 760, 18
    height = 30 + row * len(rows)
    parts = []
    for i, (req_id, start, end) in enumerate(rows):
        y = 24 + i * row
        parts.append(f'<text x="0" y="{y + 12}">{escape(req_id)}</text>')
        if start:
            x0 = 150 + (date.fromisoformat(start) - date.fromisoformat(first)).days / span * (width - 170)
            x1 = 150 + (date.fromisoformat(end) - date.fromisoformat(first)).days / span * (width - 170) if end else x0
            token = "var(--take)" if end else "var(--open)"
            parts.append(
                f'<rect x="{x0:.0f}" y="{y + 2}" width="{max(x1 - x0, 6):.0f}" height="12" rx="3" '
                f'style="fill:{token}"><title>{escape(req_id)}: {start} to {end or "open"}</title></rect>'
            )
    parts.append(f'<text x="150" y="12">{first}</text><text x="{width}" y="12" text-anchor="end">{last}</text>')
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Lead time per requirement, '
        f'from decision to passing evidence">{"".join(parts)}</svg>'
    )


def lineage(g: Graph) -> dict:
    """Nodes and edges for the D3 lineage graph: SC/Q -> D -> REQ -> bead."""
    nodes, edges = [], []
    for sc in g.sc:
        nodes.append({"id": sc, "kind": 0, "title": "success criterion"})
    for q, text in g.questions.items():
        nodes.append({"id": q, "kind": 0, "title": text.split("—")[0].strip()[:60]})
    for d, dec in g.decisions.items():
        nodes.append({"id": d, "kind": 1, "title": dec.get("decision", "")[:60]})
        edges += [[q, d] for q in ids_in(dec.get("answers", "")) if q in g.questions]
    for r, req in g.reqs.items():
        nodes.append({"id": r, "kind": 2, "title": req.get("title", "")})
        edges += [[s, r] for s in ids_in(req.get("source", "")) if s in g.decisions or s in g.sc]
    for b, bead in g.beads.items():
        nodes.append({"id": b, "kind": 3, "title": bead.get("title", "")[:60], "pass": after_passes(g.evidence.get(b))})
        edges += [[r, b] for r in ids_in(bead.get("spec_id", "")) if r in g.reqs]
    return {"nodes": nodes, "edges": edges}


def flow_data(g: Graph) -> dict:
    return {
        "chains": sc_chains(g),
        "stages": [{"name": n, "done": d, "total": t} for n, d, t in stage_counts(g)],
        "sankey": sankey_svg(g),
        "timeline": timeline_svg(g),
        "lineage": lineage(g),
    }
