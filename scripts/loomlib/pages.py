"""POC — not production code, may be deleted.

The question page and the morning review page. Both fill assets/review-page.html (ItemCard with
the plain change first and the exact wording folded, ChoiceButtons, MiniGraph, AnswerBar) and
inline assets/loom.css; nothing loads from the network.

    loom.py questions [--force]   # <root>/reports/QUESTIONS.html when more than five are open
    loom.py morning               # <root>/reports/MORNING.html: provisional (agent) decisions
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .chain import one_way
from .common import now
from .trace import Graph, build, ids_in

ASSETS = Path(__file__).resolve().parents[2] / "assets"
GROUPS = [
    {
        "key": "one-way",
        "title": "One-way doors",
        "note": "Hard to reverse, or the door is unknown: decide these yourself.",
    },
    {"key": "two-way", "title": "Two-way doors", "note": "Cheap to reverse: the work itself will confirm the default."},
]


def write_page(root: Path, name: str, data: dict) -> Path:
    from .report import inline_assets

    template = inline_assets((ASSETS / "review-page.html").read_text(encoding="utf-8"))
    payload = json.dumps(dict(data, generated=now()), ensure_ascii=False).replace("</", "<\\/")
    out = root / "reports" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("/*LOOM_DATA*/null", payload), encoding="utf-8")
    return out


def reqs_citing(g: Graph, record: str) -> list[str]:
    return sorted(r for r, req in g.reqs.items() if record in ids_in(req.get("source", "")))


def beads_on(g: Graph, reqs: list[str]) -> list[str]:
    return sorted(b for b, bead in g.beads.items() if set(ids_in(bead.get("spec_id", ""))) & set(reqs))


def related(g: Graph, reqs: list[str]) -> list[dict]:
    return [{"id": r, "title": " ".join(g.reqs[r].get("title", "").split()[:4])} for r in reqs][:6]


def question_items(g: Graph) -> list[dict]:
    answered = {q for dec in g.decisions.values() for q in ids_in(dec.get("answers", ""))}
    items = []
    for q_id, text in g.questions.items():
        if q_id in answered:
            continue
        question, _, default = text.partition("— default:")
        door = re.search(r"door:\s*(one-way|two-way)", text)
        group = "two-way" if door and door.group(1) == "two-way" else "one-way"
        reqs = reqs_citing(g, q_id)
        items.append(
            {
                "id": q_id,
                "title": question.strip().rstrip("?") + "?",
                "group": group,
                "risk": "h" if group == "one-way" else "l",
                "plain": question.strip(),
                "change": default.strip() or "no default proposed yet",
                "exact": f"- answers: {q_id}\n- decision: {default.strip()}",
                "blocks": reqs + beads_on(g, reqs),
                "related": related(g, reqs),
                "recommend": "take",
            }
        )
    return items


def morning_items(g: Graph, root: Path, repo: Path | None = None) -> list[dict]:
    """Cards for the agent's overnight answers; `exact` is the confirmation question of #18."""
    from .review import blocks as decision_blocks
    from .review import question_text

    raw: dict[str, str] = {}
    for path in sorted((root / "decisions").glob("*.md")):
        raw.update(decision_blocks(path.read_text(encoding="utf-8")))
    items = []
    for d_id, dec in sorted(g.decisions.items()):
        if not dec.get("mode", "").strip().lower().startswith("provisional (agent)"):
            continue
        questions = ids_in(dec.get("answers", ""))
        reqs = sorted(set(reqs_citing(g, d_id)).union(*(reqs_citing(g, q) for q in questions)))
        group = "one-way" if one_way(dec) else "two-way"
        items.append(
            {
                "id": d_id,
                "title": dec.get("title") or dec.get("decision", "")[:60],
                "group": group,
                "risk": "h" if group == "one-way" else "l",
                "plain": dec.get("decision", ""),
                "change": f"keep the agent's answer to {', '.join(questions) or 'its question'}",
                "exact": question_text(d_id, raw.get(d_id, ""), repo),
                "blocks": reqs + beads_on(g, reqs),
                "related": related(g, reqs),
                "recommend": "keep" if group == "one-way" else "take",
            }
        )
    return sorted(items, key=lambda i: (i["group"] != "one-way", i["id"]))


def critic_clusters(g: Graph, d_ids: list[str]) -> list[list[str]]:
    """group new D-entries that share a parent or answer the same question, so
    one decision-critic reviews each group instead of one critic per entry."""
    links = {
        d: set(ids_in(g.decisions.get(d, {}).get("parents", "")))
        | set(ids_in(g.decisions.get(d, {}).get("answers", "")))
        for d in d_ids
    }
    clusters: list[set[str]] = []
    for d in d_ids:
        joined = [c for c in clusters if any(links[d] & (links[o] | {o}) or d in links[o] for o in c)]
        merged = {d}.union(*joined)
        clusters = [c for c in clusters if c not in joined] + [merged]
    return [sorted(c) for c in sorted(clusters, key=lambda c: sorted(c)[0])]


def cmd_clusters(args: argparse.Namespace, repo: Path, root: Path) -> int:
    g = build(repo, root)
    for number, cluster in enumerate(critic_clusters(g, args.decisions), start=1):
        print(f"cluster {number}: {' '.join(cluster)}")
    return 0


def cmd_questions(args: argparse.Namespace, repo: Path, root: Path) -> int:
    items = question_items(build(repo, root))
    if len(items) <= 5 and not args.force:
        print(f"{len(items)} open question(s): ask them in the terminal; the page is written for more than five")
        return 0
    path = write_page(
        root,
        "QUESTIONS.html",
        {
            "title": f"{len(items)} open questions",
            "lead": "Each card says what the question means, the proposed answer and what it blocks. "
            "Choose, then copy the answer block back into Claude Code.",
            "groups": GROUPS,
            "items": items,
        },
    )
    print(f"open: {path.relative_to(repo).as_posix()}")
    return 0


def cmd_morning(args: argparse.Namespace, repo: Path, root: Path) -> int:
    items = morning_items(build(repo, root), root, repo)
    path = write_page(
        root,
        "MORNING.html",
        {
            "title": f"Morning review: {len(items)} decisions made overnight",
            "lead": "The agent answered these as provisional (agent) on its own branch; nothing was merged or pushed. "
            "One-way doors come first. Each card lists the beads built on the decision.",
            "groups": GROUPS,
            "items": items,
        },
    )
    print(f"open: {path.relative_to(repo).as_posix()}")
    return 0
