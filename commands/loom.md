---
description: Front door of loom. Picks one weight class for a request, makes the tracker ready, and names the one next command. Use when the person says "start here", "/loom:loom", "use loom", or asks to build or fix something with loom.
argument-hint: "[what you want to build or fix]"
---

Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/status-report.md`.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call.
Each shell call starts fresh, so a variable or alias set in one call is gone in the next.
`<root>` is `[tool.loom] root`, default `loom/`.
Terms: a bead is one unit of work with a test. A weight class is how much process a request gets.
loom exists to change the product; pick the class before any writing, so the process costs less than the change it guards.

| the session shows | do |
|---|---|
| watch matches no tracked file | say so first and propose a `[tool.loom] watch = [...]` line |
| no `.beads/` folder and no `tracker = "file"` | offer the two choices below and stop until the owner picks; plain `bd init` commits 19 files |
| `<root>/BRIEF.md` exists | say in at most five lines which SC the request fits |
| no owner present (headless `claude -p`) | overnight rules: answers are `provisional (agent)`, pick `tracker = "file"`, list every one-way door in the final report |
| the chain would change only loom records, loom tests or loom tooling | say so in one line; the owner may still want it |

```
tracker = "file"                                  # in .loom.toml; commits nothing
bd init --prefix <p> --skip-agents --skip-hooks
```

## Steps
1. Run `L status --brief` and `L status`, then `L metrics`, and show the metrics lines first -> verify: `L status` prints a `settings:` line
2. If `$ARGUMENTS` is empty, ask once what changes for a user when this is done. Offer an open bead, a loose end, or "something new" -> verify: `L bead list --status open`
3. Name the product behaviour that changes.
4. Pick one weight class and state it with a one-line reason:
   - trivial (the diff fits in one sentence, no interface changes): a `chore` bead, claim, close; no BRIEF, REQ, D-entry or verifier. Budget 30 min, about 3 dispatches.
   - normal (a behaviour change with a runnable acceptance command): the `work-packages` skill; a D-entry only for a question the code cannot settle. Budget 2 h, about 10 dispatches.
   - one-way door (published format, public interface, data migration, someone else's work): `brainstorm`, then `/loom:loom-decide`. Budget 4 h, about 15 dispatches.
   Before fanning out, read the fan-out table in front-door.md; offer a workflow, never start one unasked, because a workflow cannot ask the owner.
5. Write no REQ, D-entry or bead here. Process rules (CI, branches, pins, floors) go in `<root>/STANDARD.md`: when the owner names the first one, copy `${CLAUDE_PLUGIN_ROOT}/assets/templates/STANDARD.md` there and fill that rule.
6. Run `L trace --html`. End with `Next: <command>`, then the `open:` line the command printed -> verify: `L trace --html` prints `open:`

| excuse | reality |
|---|---|
| the fix is tiny, so I edit without a bead | under `enforce = block` the guard refuses watched edits without a claim; a `chore` bead costs one line |
| a BRIEF first makes any request safer | a BRIEF is for a one-way door or a new project; for the rest it is turns that build nothing |
| I pick the tracker myself to save the owner a question | `bd init` commits files in the owner's repo; the choice is the owner's |

**Red flags**
- a `BRIEF.md` at the repo root instead of `<root>/BRIEF.md`
- a REQ, D-entry or bead written by this command
- loom's own turns outnumber the build turns: the class is wrong

| when | read |
|---|---|
| a case the table leaves out, the BRIEF, or the `Next:` order | `${CLAUDE_PLUGIN_ROOT}/references/front-door.md` |

Writes: nothing by hand, except `<root>/STANDARD.md` when the owner names a process rule. `L trace --html` regenerates `<root>/reports/TRACE.html`; no notes, plans or reports.

## Example
The user says "/loom:loom tally misses a last line that has no newline".
You check: `printf 'a\nb' | tally` prints `lines 1`. You name the change and end with:
```
Weight class: trivial. Reason: one comparison in src/tally/count.py, no interface change.
Next: L bead new --type chore --title "tally: count a last line without newline" --acceptance "<below>", then /loom:loom-claim <id>
acceptance: lines 2 (`printf 'a\nb' | tally | grep -q '^lines 2'`)
open: loom/reports/TRACE.html
```

When not to use: a bead is already ready and you know which: run /loom:loom-claim <id>; to see where work stands, run /loom:loom-status.
