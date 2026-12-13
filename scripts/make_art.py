"""POC — not production code, may be deleted.

Generates the "Selvedge" graphic elements for loom pages:
  loom-art.svg      sprite of <symbol>s (header band, hero weave, footer selvedge, 6 glyphs),
                    colours as var(--token, light-fallback) so they follow loom.css and the theme toggle
  plate-selvedge.png / .pdf   specimen plate (canvas-design deliverable)
Deterministic: no randomness, every coordinate is on the 16-unit pitch or a fraction of it.
"""

from __future__ import annotations

import importlib
import math
import pathlib
import sys

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")

LIGHT = {
    "bg": "#fbfaf7",
    "card": "#ffffff",
    "ink": "#18202e",
    "mut": "#5b6475",
    "line": "#e3e1da",
    "open": "#c9ced8",
    "take": "#1f7a66",
    "keep": "#3b5bdb",
    "later": "#8a8f99",
    "risk-h": "#c2410c",
}
DARK = {
    "bg": "#15171c",
    "card": "#1d2027",
    "ink": "#e8eaef",
    "mut": "#9aa3b5",
    "line": "#2e323c",
    "open": "#4a5160",
    "take": "#4fc4a6",
    "keep": "#8ea6ff",
    "later": "#7d8494",
    "risk-h": "#ff8a5c",
}

P = 16  # pitch: one warp spacing
SW = 1.25  # hairline
GAP = 2.75  # gap left in the under-thread at a crossing


def c(token: str) -> str:
    return f"var(--{token},{LIGHT[token]})"


def f(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- hero weave
def hero(w: int = 1200, h: int = 352) -> str:
    cols = list(range(P, w, P))  # warp x positions
    rows = list(range(P * 2, h - P, P))  # weft y positions
    n = len(cols)
    # start column per row: smooth wave + slow drift -> left is unwoven, right is cloth
    starts = []
    for i, _ in enumerate(rows):
        s = 0.18 + 0.20 * (0.5 + 0.5 * math.sin(i * 0.9)) + 0.16 * (0.5 + 0.5 * math.sin(i * 0.37 + 1.3))
        starts.append(int(round(n * s)))
    # thread colour per row (a condition, never decoration)
    role = []
    for i in range(len(rows)):
        if i % 4 == 1:
            role.append("take")
        elif i % 7 == 3:
            role.append("keep")
        else:
            role.append("later")
    loose = len(rows) // 2 + 1  # exactly one loose end
    role[loose] = "risk-h"
    starts[loose] = max(starts) + 3

    def over(ri: int, ci: int) -> bool:  # plain weave: weft over warp on even sum
        return (ri + ci) % 2 == 0

    parts = []
    # warp: vertical, broken where a woven weft passes over it
    for ci, x in enumerate(cols):
        ys = [(rows[ri]) for ri in range(len(rows)) if ci >= starts[ri] and over(ri, ci)]
        y0 = P
        segs = []
        for y in ys:
            segs.append((y0, y - GAP))
            y0 = y + GAP
        segs.append((y0, h - P))
        # warp fades in from the left: set-up threads are lighter
        tone = "open"
        d = " ".join(f"M{f(x)} {f(a)}V{f(b)}" for a, b in segs if b > a)
        parts.append(f'<path d="{d}" stroke="{c(tone)}"/>')
    # weft: horizontal from its start column to the right edge, broken where it goes under
    for ri, y in enumerate(rows):
        s = starts[ri]
        x0 = cols[s] - P / 2
        segs = []
        for ci in range(s, n):
            x = cols[ci]
            if not over(ri, ci):
                segs.append((x0, x - GAP))
                x0 = x + GAP
        segs.append((x0, w - P / 2))
        d = " ".join(f"M{f(a)} {f(y)}H{f(b)}" for a, b in segs if b > a)
        parts.append(f'<path d="{d}" stroke="{c(role[ri])}"/>')
        if role[ri] == "risk-h":
            # the one loose end: a free tail that turns down into empty cloth, ends open
            xs = cols[s] - P / 2
            parts.append(
                f'<path d="M{f(xs)} {f(y)}C{f(xs - P * 1.5)} {f(y)} {f(xs - P * 2)} {f(y + P * 0.5)} '
                f'{f(xs - P * 2.5)} {f(y + P * 0.5)}" stroke="{c("risk-h")}"/>'
            )
            parts.append(
                f'<circle cx="{f(xs - P * 2.5 - 2.5)}" cy="{f(y + P * 0.5)}" r="2.5" '
                f'fill="none" stroke="{c("risk-h")}"/>'
            )
        if role[ri] == "take":
            # knot where the decision first meets its requirement (a bead)
            parts.append(f'<circle cx="{f(cols[s])}" cy="{f(y)}" r="2.75" fill="{c("take")}"/>')
        if role[ri] == "keep":
            parts.append(f'<circle cx="{f(cols[s])}" cy="{f(y)}" r="2.75" fill="none" stroke="{c("keep")}"/>')
    return (
        f'<symbol id="loom-hero" viewBox="0 0 {w} {h}">'
        f'<g fill="none" stroke-width="{SW}" stroke-linecap="round">{"".join(parts)}</g></symbol>'
    )


# ---------------------------------------------------------------- header band
def header(w: int = 1200, h: int = 64) -> str:
    parts = []
    first = int(w * 0.56)
    cols = list(range(first - first % P + P, w, P))
    for i, x in enumerate(cols):
        # warp being set up: length grows towards the right edge
        t = i / max(1, len(cols) - 1)
        top = h - P - (h - 2 * P) * min(1.0, 0.15 + t * 1.1)
        parts.append(f'<path d="M{x} {f(top)}V{h - P}" stroke="{c("open")}"/>')
    # two first picks, entering from the right
    y1, y2 = h - P - 8, h - P - 16
    for y, tok, start in ((y1, "take", cols[len(cols) * 2 // 5]), (y2, "later", cols[len(cols) * 3 // 5])):
        segs, x0 = [], start - P / 2
        for i, x in enumerate(cols):
            if x < start:
                continue
            if (i + y // 8) % 2:
                segs.append((x0, x - GAP))
                x0 = x + GAP
        segs.append((x0, w - P / 2))
        parts.append(f'<path d="{" ".join(f"M{f(a)} {y}H{f(b)}" for a, b in segs if b > a)}" stroke="{c(tok)}"/>')
    parts.append(f'<path d="M0 {h - 0.5}H{w}" stroke="{c("line")}" stroke-width="1"/>')
    return (
        f'<symbol id="loom-header" viewBox="0 0 {w} {h}" preserveAspectRatio="xMaxYMax meet">'
        f'<g fill="none" stroke-width="{SW}" stroke-linecap="round">{"".join(parts)}</g></symbol>'
    )


# ---------------------------------------------------------------- footer selvedge
def footer(w: int = 1200, h: int = 48) -> str:
    parts = [f'<path d="M0 0.5H{w}" stroke="{c("line")}" stroke-width="1"/>']
    cols = list(range(P, w, P))
    base = 30
    for i in range(0, len(cols) - 1, 2):
        a, b = cols[i], cols[i + 1]
        # each pair of warp threads turned back and tied: the finished edge
        parts.append(f'<path d="M{a} 10V{base}A{P / 2} {P / 2} 0 0 0 {b} {base}V10" stroke="{c("open")}"/>')
    # the hem: two picks across, the inner one dyed "finished"
    for y, tok in ((16, "take"), (22, "later")):
        segs, x0 = [], 4.0
        for i, x in enumerate(cols):
            if (i + y // 6) % 2:
                segs.append((x0, x - GAP))
                x0 = x + GAP
        segs.append((x0, w - 4))
        parts.append(f'<path d="{" ".join(f"M{f(a)} {y}H{f(b)}" for a, b in segs if b > a)}" stroke="{c(tok)}"/>')
    return (
        f'<symbol id="loom-footer" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMin slice">'
        f'<g fill="none" stroke-width="{SW}" stroke-linecap="round">{"".join(parts)}</g></symbol>'
    )


# ---------------------------------------------------------------- glyphs (24 grid)
GLYPHS = {
    "open": ("open", "M7 4V20M12 4V20M17 4V20"),
    "crossing": ("take", "M12 4V9.25M12 14.75V20M4 12H20"),
    "knot": ("take", "M12 4V9M12 15V20M4 12H8.5M15.5 12H20"),
    "held": ("keep", "M4 12H15A3 3 0 0 1 15 18"),
    "loose": ("risk-h", "M4 12H11C15 12 15 17 18.5 17"),
    "selvedge": ("take", "M8 4V14A4 4 0 0 0 16 14V4M4 9H20"),
}


def glyphs() -> str:
    out = []
    for name, (tok, d) in GLYPHS.items():
        extra = ""
        if name == "knot":
            extra = f'<circle cx="12" cy="12" r="3.25" fill="{c(tok)}" stroke="none"/>'
        if name == "loose":
            extra = '<circle cx="20" cy="17" r="1.5" fill="none"/>'
        out.append(
            f'<symbol id="loom-g-{name}" viewBox="0 0 24 24"><g fill="none" stroke="{c(tok)}" '
            f'stroke-width="1.5" stroke-linecap="round"><path d="{d}"/>{extra}</g></symbol>'
        )
    return "".join(out)


def sprite() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">'
        '<!-- loom Selvedge sprite. Use: <svg class=loom-hero><use href="#loom-hero"/></svg>. '
        "Colours follow loom.css tokens; fallbacks are the light theme. -->"
        + header()
        + hero()
        + footer()
        + glyphs()
        + "</svg>\n"
    )


# ---------------------------------------------------------------- specimen plate
def resolve(svg: str, pal: dict) -> str:
    for k in LIGHT:
        svg = svg.replace(f"var(--{k},{LIGHT[k]})", pal[k])
    return svg


def inner(symbol: str) -> str:
    return symbol[symbol.index(">") + 1 : symbol.rindex("</symbol>")]


def plate() -> str:
    W, H, M = 2400, 3580, 176
    s = (W - 2 * M) / 1200  # bands span the measure exactly
    mono = "JetBrains Mono"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="{LIGHT["bg"]}"/>',
    ]

    def label(x, y, text, anchor="start", col=LIGHT["mut"], size=17, ls=3.2):
        out.append(
            f'<text x="{x}" y="{y}" font-family="{mono}" font-size="{size}" letter-spacing="{ls}" '
            f'fill="{col}" text-anchor="{anchor}">{text}</text>'
        )

    def rule(y, col=LIGHT["line"]):
        out.append(f'<path d="M{M} {y}H{W - M}" stroke="{col}" stroke-width="1.5"/>')

    # top reference line
    label(M, M, "PLATE 01")
    label(W / 2, M, "SELVEDGE", "middle")
    label(W - M, M, "LOOM · ELEMENTS", "end")
    rule(M + 28)

    # wordmark: thin, large, alone
    out.append(
        f'<text x="{M - 8}" y="{M + 330}" font-family="Jura" font-weight="300" font-size="300" '
        f'letter-spacing="6" fill="{LIGHT["ink"]}">loom</text>'
    )
    label(M, M + 400, "WARP HOLDS STILL  ·  WEFT TRAVELS  ·  THE EDGE PROVES IT", size=16, ls=4)

    def band(sym, y, w, h, pal, tag, ref):
        out.append(f'<g transform="translate({M} {y}) scale({s})">{resolve(inner(sym), pal)}</g>')
        label(M, y - 22, tag)
        label(W - M, y - 22, ref, "end")
        return y + h * s

    y = M + 560
    y = band(header(), y, 1200, 64, LIGHT, "A — HEADER", "SET-UP · 1200 × 64") + 120
    y = band(hero(), y, 1200, 352, LIGHT, "B — HERO", "CLOTH · 1200 × 352 · PITCH 16") + 110

    # dark specimen of the hero on its own ground
    pad = 64
    sd = (W - 2 * M - 2 * pad) / 1200
    dh = int(352 * sd) + 2 * pad
    out.append(f'<rect x="{M}" y="{y}" width="{W - 2 * M}" height="{dh}" rx="10" fill="{DARK["bg"]}"/>')
    out.append(f'<g transform="translate({M + pad} {y + pad}) scale({sd})">{resolve(inner(hero()), DARK)}</g>')
    label(M, y + dh + 40, "B′ — SAME CLOTH, DARK GROUND")
    label(W - M, y + dh + 40, "THREADS KEEP THEIR MEANING", "end")
    y += dh + 150

    y = band(footer(), y, 1200, 48, LIGHT, "C — FOOTER", "SELVEDGE · 1200 × 48") + 150

    # glyph row
    label(M, y - 22, "D — MARKS")
    label(W - M, y - 22, "24 GRID · STROKE 1.5", "end")
    rule(y)
    names = list(GLYPHS)
    gw = (W - 2 * M) / len(names)
    gs = 5.0
    for i, name in enumerate(names):
        tok, d = GLYPHS[name]
        cx = M + gw * i + gw / 2
        sym = [x for x in glyphs().split("</symbol>") if f'id="loom-g-{name}"' in x][0] + "</symbol>"
        out.append(f'<g transform="translate({cx - 12 * gs} {y + 70}) scale({gs})">{resolve(inner(sym), LIGHT)}</g>')
        label(cx, y + 70 + 24 * gs + 64, name.upper(), "middle", LIGHT["ink"], 18, 4)
        label(cx, y + 70 + 24 * gs + 96, f"--{tok}", "middle", LIGHT["mut"], 15, 1.5)
    y += 70 + 24 * gs + 140
    rule(y)

    # palette as thread swatches: one hairline + one knot each
    y += 90
    sw = [("open", "UNDYED"), ("later", "LATER"), ("take", "FINISHED"), ("keep", "HELD"), ("risk-h", "LOOSE")]
    pw = (W - 2 * M) / len(sw)
    for i, (tok, name) in enumerate(sw):
        x0 = M + pw * i
        out.append(
            f'<path d="M{x0} {y}H{x0 + pw - 48}" stroke="{LIGHT[tok]}" stroke-width="3" stroke-linecap="round"/>'
        )
        out.append(f'<circle cx="{x0}" cy="{y}" r="7" fill="{LIGHT[tok]}"/>')
        label(x0, y + 46, name, size=15, ls=3)
        label(x0, y + 74, f"{LIGHT[tok]} / {DARK[tok]}", size=14, ls=1)

    # colophon
    y += 74 + 120
    rule(y)
    label(M, y + 44, "ONE LOOSE END PER COMPOSITION")
    label(W - M, y + 44, "2026 · 12", "end")
    assert y + 44 + M * 0.8 <= H, y  # 3392 + 44 + 141 = 3577
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "loom-art.svg").write_text(sprite(), encoding="utf-8")
    svg = plate()
    (OUT / "plate-selvedge.svg").write_text(svg, encoding="utf-8")
    cairosvg = importlib.import_module("cairosvg")  # optional: only the specimen plate needs it
    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(OUT / "plate-selvedge.png"))
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(OUT / "plate-selvedge.pdf"))
    print("ok", OUT)
