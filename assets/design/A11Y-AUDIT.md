## Accessibility Audit: loom report pages (handbook, trace, flow, review, Selvedge demo)
**Standard:** WCAG 2.1 AA | **Date:** 2026-12-12 | **Method:** jsdom structure scan, token contrast computation, code review. Not yet tested with VoiceOver/NVDA or at 200 % zoom in a real browser.

### Summary
**Issues found:** 13 | **Critical:** 1 | **Major:** 5 | **Minor:** 7
**Fixed in this pass:** 8 (marked FIXED). The other 5 go into the report bead's acceptance criteria.

### Findings

#### Perceivable
| # | Issue | WCAG | Severity | Recommendation / status |
|---|---|---|---|---|
| 1 | Amber `.mark` text in flow page: `--risk-m` #b7791f on bg = 3.49:1 | 1.4.3 | Major | FIXED: text uses `light-dark(#8a5a12,#f2c14e)` = 5.66:1 / 10.7:1. Rule: `--risk-m` is a fill, never a text colour. |
| 2 | "open" state segment in state strip: `--open` fill vs bg = 1.51:1 (light), 2.25:1 (dark) — the state is invisible as a shape | 1.4.11 | Major | FIXED: every strip segment gets a 1 px inset ring in `--mut` (5.7:1 / 7.1:1). |
| 3 | Trace state strip: links have no text, name only via `title` | 1.1.1 / 2.4.4 | Major | FIXED: `aria-label="REQ-…: title, state"`. |
| 4 | Review strip buttons show only the number | 2.4.4 | Minor | FIXED: `aria-label="Q-…: title"`. |
| 5 | Stage progress track uses `--open` (1.5:1) | 1.4.11 | Minor | Open: keep the "n of m" text next to every bar (already present in trace); add it wherever a bar appears. |
| 6 | Handbook uses 11.5 px text for captions | 1.4.4 (readability) | Minor | Open: floor 12 px in the report CSS. |
| 7 | Selvedge "open" mark / warp lines at 1.5:1 | 1.4.11 | Minor | Decorative in header/hero/footer (aria-hidden) = fine. If the "open" glyph is used as a status icon, draw it in `--later` (3.1:1) or `--mut`. |

#### Operable
| # | Issue | WCAG | Severity | Recommendation / status |
|---|---|---|---|---|
| 8 | Flow DAG: nodes react to mouse click only | 2.1.1 | Critical | FIXED: nodes are `role=button` with aria-label behind one tab stop (roving tabindex: the current node has `tabindex=0`, the others `-1`; the SVG itself is no stop). Arrows, Home and End move between nodes; Alt, Ctrl and Meta with any key, and Shift with an arrow, Home or End, stay with the browser. Enter/Space (also with Shift, as on a native button) shows the chain, Escape resets. The trace state strip follows the same pattern. Measured in Chrome, Tab order on TRACE: theme buttons, each "Needs you" summary and its Copy button, one strip link, one lineage node. METRICS (accepted standard, 2026-12-14): chart points, duration bars and event ticks are not focusable. Each chart is `role=img`, named by its heading and described by its one-sentence caption (`aria-describedby`), which names its "Data:" table. Those tables (caption, `th scope` on header and row cells, focusable labelled scroll region, row count in the summary) are the keyboard and screen-reader route. |
| 9 | No explicit focus style; default ring disappears on coloured fills | 2.4.7 | Major | FIXED: `:focus-visible` = 2 px `--keep` outline, offset 2 px, on every page and in loom.css. |
| 10 | Small targets: theme toggle ~24 px high, handbook strip 30×26 | 2.5.5 (AAA) / 2.5.8 (2.2 AA, 24 px) | Minor | FIXED: buttons are at least 24×24 px; TRACE, QUESTIONS and METRICS give 44 px hit areas on touch via `@media (pointer:coarse)`. |
| 11 | Smooth scroll ignores motion preference | 2.3.3 (AAA) | Minor | FIXED: `prefers-reduced-motion` disables smooth scroll and transitions. |

#### Understandable
| # | Issue | WCAG | Severity | Recommendation / status |
|---|---|---|---|---|
| 12 | Review reference page is `lang="de"` with German copy | 3.1.1 | Minor | Correct for its content, but the plugin is English only: the generated QUESTIONS/REVIEW pages must be `lang="en"`. |

#### Robust
| # | Issue | WCAG | Severity | Recommendation / status |
|---|---|---|---|---|
| 13 | "Copied" and "n accepted" changes are not announced | 4.1.3 | Major | FIXED: one `<div class="sr-only" role="status" aria-live="polite" id="live">` per page; copy and choice handlers write their message into it (TRACE: "Copied /loom:…"). |
| — | Handbook heading order starts with sidebar h4 before h1 | 1.3.1 | (Minor, counted in 6) | Open: sidebar group titles as `<p>` inside `<nav aria-label="Sections">`. |
| — | Selvedge demo had no landmark/h1 | 1.3.1 | — | FIXED: `<main>` + visually hidden h1. |

### Color Contrast Check (tokens)
| Element | Foreground | Background | Light | Dark | Required | Pass? |
|---|---|---|---|---|---|---|
| Body text | --ink | --bg | 15.7:1 | 14.9:1 | 4.5:1 | ✅ |
| Secondary text | --mut | --bg / --card | 5.7 / 6.0 | 7.1 / 6.4 | 4.5:1 | ✅ |
| take/keep/risk-h as text | token | --bg | 5.0 / 5.4 / 5.0 | 8.4 / 7.7 / 7.7 | 4.5:1 | ✅ |
| --later as text | #8a8f99 | --bg | 3.1:1 | 4.8:1 | 4.5:1 | ❌ light: never use for text |
| --risk-m as text | #b7791f | --bg | 3.5:1 | 10.7:1 | 4.5:1 | ❌ light: fill only (fixed in #1) |
| on-fill on take/keep/risk-h | #fff / #111 | fill | 5.2 / 5.7 / 5.2 | 8.8 / 8.1 / 8.1 | 4.5:1 | ✅ |
| on-amber on risk-m | #111 | #b7791f | 5.2:1 | 11.3:1 | 4.5:1 | ✅ |
| #111 on --later | #111 | #8a8f99 | 5.8:1 | 5.0:1 | 4.5:1 | ✅ (on-fill white on later = 3.25 ❌, keep #111) |
| Strip segment edge | --mut ring | --bg | 5.7:1 | 7.1:1 | 3:1 | ✅ (after fix) |
| Card border | --line | --bg | 1.25:1 | 1.4:1 | — | decorative, OK (cards are not controls) |

### Keyboard Navigation
| Element | Tab | Enter/Space | Escape | Arrows |
|---|---|---|---|---|
| Theme toggle (3 buttons) | yes | sets mode, aria-pressed | — | — (could be a radiogroup later) |
| State strip (trace) | one stop: the current link (the first on load) | follows the link to its table row | — | previous/next link; Home/End first/last |
| Choice buttons (accept/keep/later) | yes | toggles, aria-pressed | — | — |
| "What needs doing" rows (details) | yes | open/close | — | — |
| Flow DAG nodes | one stop: the current node (the first on load); the SVG is no stop | show chain | resets | previous/next node; Home/End first/last; Tab out and back returns to the same node |
| Metrics charts (points, bars, ticks) | no: hover only; a click on a bar highlights that bead in every chart, mouse only, tables unchanged | — | — | — |
| Metrics category chips (4) | yes | show or hide the category in charts and tables, aria-pressed, live message | — | — |
| Metrics "Clear highlight" | yes, only while a highlight is set | clears it, live message; focus moves to the bead chart (`tabindex=-1`, no tab stop) | — | — |
| Metrics park and override cards | the newest 4: one "more" summary per long reason, one Copy per open park; then one "Show all N" | open the full reason; copy the next command; show the older cards | — | — |
| Metrics "Data:" tables | summary, then one stop per scroll region | open/close | — | scroll the table |
| Copy buttons | yes | copy; the live region announces "Copied /loom:…" (the button label stays "Copy") | — | — |

Measured with headless Chrome on generated METRICS.html pages for synthetic tally runs of 40 and 120 beads: 19 and 18 tab stops by default, never more than 21 at any size, and one more (22) while a highlight shows "Clear highlight". Opening every fold adds the table regions and up to 2 stops per older card behind "Show all N". Order: skip link, Trace, Auto, Light, Dark, the four category chips, the Data summaries of commits and of beads, each shown card's "more" and Copy, "Show all N", then the Data summary of events.

Measured with Chrome on a generated TRACE.html: Auto, Light, Dark, "Needs you" summary, its Copy button (beside the summary, not inside it), next summary, one strip link, one lineage node, then back to the page start. Alt, Ctrl, Meta and Shift with an arrow key are not taken by the strip or the graph; Shift+Enter and Shift+Space still show a lineage node's chain. Strip links keep the browser's Enter (Shift+Enter opens a new window); the strip adds only Space, which follows the link.

### Screen Reader (expected, not yet tested on a device)
| Element | Announced as | Issue |
|---|---|---|
| Strip item (trace) | "REQ-CHAIN-01: …, pass, link" | none after fix |
| Flow node | "D-004, chain. Press Enter to show its chain, Escape to reset, button" | none after fix |
| Copy feedback | "Copied /loom:…" via the live region | none after fix (#13) |
| Hero weave | "Woven field: requirements as warp, decisions as weft, image" | fine; header/footer are aria-hidden |

### Priority Fixes still open (for the report bead)
1. Done: **live region for copy/choice feedback (#13)**.
2. **lang="en" on generated question/review pages (#12)**: wrong pronunciation for every screen reader.
3. **Handbook nav headings (—)** and **12 px text floor (#6)**.
4. **Text next to every progress bar (#5)**; the 44 px touch targets (#10) are done.
5. Manual pass: VoiceOver on macOS + 200 % zoom on all four pages before the report bead closes.
