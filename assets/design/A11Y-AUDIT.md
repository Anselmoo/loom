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
| 8 | Flow DAG: nodes react to mouse click only | 2.1.1 | Critical | FIXED. TRACE (accepted standard, 2026-12-14): the lineage drawings ("One record", "All records") are `role=img` without tab stops; the keyboard route is the record picker plus the chain as a list by stage. Every id list (Needs-you referrers, the chain list, the requirements table, the strip) is one roving group: one tab stop, arrows, Home and End move inside it, Enter opens that record's chain. Alt, Ctrl, Meta and Shift with any key stay with the browser. The flow figure has no tab stop; its blocks are reached through the select "Show in the requirements table". METRICS (accepted standard, 2026-12-14): chart points, duration bars and event ticks are not focusable. Each chart is `role=img`, named by its heading and described by its one-sentence caption (`aria-describedby`), which names its "Data:" table. Those tables (caption, `th scope` on header and row cells, focusable labelled scroll region, row count in the summary) are the keyboard and screen-reader route. |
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
| State strip (trace, 60 requirements or fewer) | one stop: the current tile (the first on load) | jumps to the row, switching the table filter when the row is hidden | — | previous/next tile; Home/End first/last |
| State counts (trace, 5) | yes | filter the requirements table by that state, aria-pressed, live message; again to go back | — | — |
| Id groups (trace: Needs-you referrers, chain list, table chips) | one stop per group | open the record's chain under Lineage | — | previous/next id; Home/End first/last |
| Flow select (trace) | yes | the same table filter as a flow block | — | choose a block |
| Lineage picker and views (trace) | input, Show chain, One record, All records; the drawing's scroll region | show the chain; switch the view, aria-pressed | — | scroll the drawing |
| Choice buttons (accept/keep/later) | yes | toggles, aria-pressed | — | — |
| "What needs doing" rows (details) | yes | open/close | — | — |
| Lineage, flow, chains, bar (trace) | no: `role=img`; hover shows a tooltip. A click on a bar segment filters the table like its state count, a click on a chain dot opens that step's first record under "One record", a click on a flow block filters the table, a click on a lineage node selects it. The counts, the picker, the chain list and the select are the keyboard route | — | — | — |
| Metrics charts (points, bars, ticks) | no: hover only; a click on a bar highlights that bead in every chart, mouse only, tables unchanged | — | — | — |
| Metrics category chips (4) | yes | show or hide the category in charts and tables, aria-pressed, live message | — | — |
| Metrics "Clear highlight" | yes, only while a highlight is set | clears it, live message; focus moves to the bead chart (`tabindex=-1`, no tab stop) | — | — |
| Metrics park and override cards | the newest 4: one "more" summary per long reason, one Copy per open park; then one "Show all N" | open the full reason; copy the next command; show the older cards | — | — |
| Metrics "Data:" tables | summary, then one stop per scroll region | open/close | — | scroll the table |
| Copy buttons | yes | copy; the live region announces "Copied /loom:…" (the button label stays "Copy") | — | — |

Measured with headless Chrome on generated METRICS.html pages for synthetic tally runs of 40 and 120 beads: 19 and 18 tab stops by default, never more than 21 at any size, and one more (22) while a highlight shows "Clear highlight". Opening every fold adds the table regions and up to 2 stops per older card behind "Show all N". Order: skip link, Trace, Auto, Light, Dark, the four category chips, the Data summaries of commits and of beads, each shown card's "more" and Copy, "Show all N", then the Data summary of events.

Measured with headless Chrome on a generated TRACE.html (a synthetic tally project, 357 requirements, 2 missing ids, 1 failing record): 30 tab stops by default, 35 with every fold open and "All records" on; the reference page has 30 and 34. The count does not grow with requirements, decisions or beads: 29 before the page script runs at 63 and at 630 requirements (a test). Each Needs-you card shows three rows and folds the rest, so 12 missing ids and 6 failing records give 38. Order: skip link, Metrics, Auto, Light, Dark, per missing id its chips, fold and Copy, per failing record its chips and Copy, the "Also open" fold, five state counts, the flow select, the record picker, Show chain, two views, the drawing, the chain list, the lead-time toggle, the table filter, its region and its chips. No duplicate ids, nothing focusable inside `role=img`, no control inside a summary.

### Screen Reader (expected, not yet tested on a device)
| Element | Announced as | Issue |
|---|---|---|
| Strip item (trace) | "REQ-OUT-01: a single file prints as one JSON object, done, link" | none after fix |
| Id chip (trace) | "D-004 · missing, button, opens its chain under Lineage" | none |
| State bar (trace) | "350 requirements: 124 done, 45 in progress, 72 waiting, 18 deferred, 91 broken., image" | none |
| Copy feedback | "Copied /loom:…" via the live region | none after fix (#13) |
| Hero weave | "Woven field: requirements as warp, decisions as weft, image" | fine; header/footer are aria-hidden |

### Priority Fixes still open (for the report bead)
1. Done: **live region for copy/choice feedback (#13)**.
2. **lang="en" on generated question/review pages (#12)**: wrong pronunciation for every screen reader.
3. **Handbook nav headings (—)** and **12 px text floor (#6)**.
4. **Text next to every progress bar (#5)**; the 44 px touch targets (#10) are done.
5. Manual pass: VoiceOver on macOS + 200 % zoom on all four pages before the report bead closes.
