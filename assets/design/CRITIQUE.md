## Design Critique: loom review page + trace page (for non-programmer users)
**Date:** 2026-12-12 · **Stage:** reference designs before the report bead · **Method:** headless Chrome screenshots at 1280 px, light mode. A11y details are in A11Y-AUDIT.md.

### Overall Impression
Both pages now have a clear spine: a headline, a state overview, then grouped work. The review page reads like a conversation. The trace page is still a tool for someone who already knows what SC, Q, REQ, D and bead mean. The biggest opportunity is the same on both pages: **every code (D-004, REQ-CHAIN-01, SC-1) needs a plain name next to it**, and the critic's proposed change must be written in the same plain language as the explanation above it.

---

### Review page (question/objection round)

#### Usability
| Finding | Severity | Recommendation |
|---|---|---|
| "Proposed change" box is engineer text ("reversal: trace --strict names a loose end…", "strictness ask > auto-two-way") while the explanation above is plain. A non-programmer has to accept something they cannot read. | 🔴 Critical | Two layers: a plain sentence first ("loom will refuse a hand-written claim file"), the exact wording for the session folded under "Exact wording". |
| Mini graph shows only ids (D-003, D-012). The user cannot tell what a neighbour is about. "Steht für sich" with one node wastes half the card. | 🟡 Moderate | Node label = id + 3-word title, or a tooltip with the title. Hide the graph when there is only one node. |
| "Alle Empfehlungen übernehmen" and "Zurücksetzen" look identical. The useful action and the action that throws work away have the same weight. | 🟡 Moderate | Accept-all as primary (filled `--take`), Reset as a quiet text button with a confirm. |
| "Antwortblock kopieren" is active at "0 von 17 entschieden". | 🟡 Moderate | Disabled until at least one decision, or label "Copy (17 still open)". |
| The state strip shows bare numbers (004, 016…) in grey before anything is chosen. It means nothing until used. | 🟢 Minor | Prefix "D-", and show a short title on hover/focus (aria-label already added). |

#### Visual Hierarchy
- **What draws the eye first:** the H1 and the role diagram. Correct.
- **Reading flow:** intro → strip → group "Echte Fehler" → cards. Good. The right-hand mini graph pulls the eye away from the buttons in the left column.
- **Emphasis:** the star recommendation line is well placed right above the buttons.

#### Consistency
| Element | Issue | Recommendation |
|---|---|---|
| Colour | The "Prüfer/Einwand" box in the role diagram is amber, the same colour as "Risiko mittel". A role gets a risk colour. | Role boxes neutral (`--card` + `--line`), the critic marked by an icon or label, not amber. |
| Legend | One row mixes 4 state colours and 3 risk colours. | Two legends: state (under the strip) and risk (only where risk chips appear). |
| Language | German copy, English proposals; the plugin itself is English only. | The generated page is English throughout (`lang="en"`); the German version is only this reference. |

#### Bugs seen in the render
- The caption under the role diagram is cut off at both ends ("ts ändert sich ohne dein Ja … Ow"). It needs wrapping.
- D-016 graph: the label "rot gestrichelt: Widerspruch" collides with node D-015, and the dashed line runs into the node. The caption needs a fixed slot below the graph.

---

### Trace page

#### Usability
| Finding | Severity | Recommendation |
|---|---|---|
| Stage tiles speak in codes: "3 SC · 18 Q", "REQ 26", "Bead 5". | 🔴 Critical | Plain title, code small: "Goals & questions · 3 goals, 18 questions", "Requirements · 26", "Work packages · 5 of 26". |
| "What needs doing" lists "In progress" and "Done" as rows. Done is not something to do, and it dilutes the two real asks. | 🟡 Moderate | Split into "Needs you" (broken link, attention) and "Status" (waiting, in progress, done) as one compact line. |
| Progress bars measure different things per tile ("1 without source" almost full, "Post-mortem 0 · none needed" full green). A full green bar for zero looks like success that isn't. | 🟡 Moderate | One rule: bar = share done of what is expected. No expectation → no bar, just "—". |
| The chain per success criterion clips its first label ("uestion", "Q-01..04" cut). | 🟡 Moderate | Pad the first and last step, or left-align the first label. |
| The matrix is long (26 rows) and mostly "no bead / –". | 🟢 Minor | Collapse groups by default except the one with a problem; show "7 rows · 1 in progress" in the group header. |

#### Visual Hierarchy
- **What draws the eye first:** the H1, then the red "Broken link" row. Correct: the one real error wins.
- **Reading flow:** tiles → to-do → strip → chains → matrix goes from overview to detail. Good.
- **Emphasis:** "20 Requirements wait for beads" is grey and calm, as agreed. Good.

#### Consistency
| Element | Issue | Recommendation |
|---|---|---|
| Commands | Slash commands sit right-aligned in mono pills; a non-programmer doesn't know where to type them. | Add once at the top: "Type these in Claude Code", and a copy button on each pill. |
| Bead chips | In the matrix `tally-1` is amber (attention), elsewhere amber means risk. | Fine if amber = "needs attention" everywhere, and the legend says so. |

---

### What Works Well
- The red-only-for-real-errors rule works: the eye finds the single broken link immediately.
- Grouping by weight on the review page ("Echte Fehler", "Widersprüche") and the "Was heißt das?" layer are exactly right for non-programmers.
- The sticky bottom bar ("0 von 17 entschieden" + copy) gives a clear finish line.
- The chain per success criterion with "next step here" / "broken here" is the most understandable graphic on either page.

### Priority Recommendations (into the report bead's acceptance criteria)
1. **Plain names before codes on both pages.** Every id gets a title next to it; stage tiles use words. Test: someone who has never seen loom explains the trace page in 60 seconds.
2. **Two-layer proposals on the review page.** A plain sentence first, the exact wording folded under it. The answer block still carries the exact wording.
3. **Fix the three layout bugs:** the clipped caption, the graph label collision, the clipped chain label.
4. **"Needs you" vs "Status" split** on the trace page, and one rule for progress bars.
5. **Button weight:** accept-all primary, reset quiet with confirm, copy disabled at 0.
