---
description: Shows on one screen what a user can do now, the chain per area, loose ends, the claimed bead, drift, overrides, owner questions and the next command. Use when the user asks "where am I?", for status or progress, or what to do next.
---
Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/status-report.md`. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.
Edit no file under `<root>/`; this command reports. Terms: a bead is one unit of work; a loose end is a trace link with no target.
Writes: nothing. `L trace --html` regenerates TRACE.html.

1. Run `L status`, `L bead list --status in_progress`, `L bead list --status open`, `L waiting` and `L metrics` -> verify: `L status` ends with a `next:` line
2. Show the `progress` and `streams` lines of `L status` first, as printed, then the `L metrics` lines: they say where the work went.
3. **User can now**: one line on what a user of the product can do that was not possible before.
4. **Drift**: write the `drift:` line of `L status` as the first table below says.
5. Add **Settings** (as printed), **Claimed**, **Chain per area**, **Loose ends** (every `LOOSE` line unchanged) and **Overrides**.
6. **Due**: each fix-on-fix alert is a post-mortem, not a comment: `L pm new --trigger fix-on-fix --beads <id>` (the `post-mortem` skill).
7. Pick `Next:` from the second table below.
8. Run `L trace --html`, and `L questions --force` when owner questions are open. End with `Next: <command>`, then the `open:` line of each page command -> verify: `L trace --html` prints an `open:` line

| the drift line shows | do |
|---|---|
| `drift: none` | write `**Drift**: this session changed no product file` |
| `drift: <n> product files changed since <base>` | write `**Drift**: <n> product files changed since <base>` |
| `drift: unknown` | write `**Drift**: unknown, no main or claim to compare with` |

| status shows | do |
|---|---|
| five or more open owner questions | stop new work; `Next: /loom:loom-decide` |
| `waiting for the owner:` with a bundle marked `(urgent)` | `Next: /loom:loom-decide`: the claimed bead waits on it |
| a `next:` other than `/loom:loom-trace` | `Next:` is that command |
| `next: /loom:loom-trace`, first `LOOSE` line `req-without-bead` | the `work-packages` skill creates the bead with `--spec-id <REQ>` |
| first `LOOSE` line `question-unanswered` | `/loom:loom-decide` |
| first `LOOSE` line `decision-uncited` | cite it in the REQ `source:` it settles |
| first `LOOSE` line `decision-superseded` | cite the D it names in the REQ `source:`, or fix `superseded by:` |
| first `LOOSE` line `bead-without-req` | `L bead update <id> --spec-id REQ-..` |
| first `LOOSE` line `evidence-not-passing` | `/loom:loom-close <id>` or `/loom:loom-close park <id> <reason>` |
| first `LOOSE` line `pm-without-change` | fill `change:` with a gate, test or STANDARD line |
| first `LOOSE` line `dangling` | fix the id or create the missing file |
| first `LOOSE` line of any other kind | the command its `LOOSE` line names |

| excuse | reality |
|---|---|
| `drift: none` means nothing went wrong, so leave **Drift** out | it means no product file changed since the base: the work so far gives a user nothing new |
| `L status` printed `next: /loom:loom-trace`, so copy it | trace redraws the map and moves no work; the first `LOOSE` line's action does |

**Red flags**
- a report without a **Drift** line
- `Next: /loom:loom-trace`

| when | read |
|---|---|
| the owner asks for progress per epic or a milestone review | `${CLAUDE_PLUGIN_ROOT}/references/status.md` |

## Example
The user asks "where am I?". tally-1 is closed and tally-2 is ready.
Two commits since main touched only `tests/` and `loom/`, so `L status` prints `drift: none`. You report, plain words first:
```
**User can now**: run `tally --json notes.txt` and get one JSON object
**Drift**: this session changed no product file
Next: /loom:loom-claim tally-2
open: loom/reports/TRACE.html
```

When not to use: to answer open questions; run /loom:loom-decide.
