---
description: Front door of loom. Picks one weight class for a request, makes the tracker ready, and names the one next command. Use when the person says "start here", "/loom:loom", "use loom", or asks to build or fix something with loom.
argument-hint: "[what you want to build or fix]"
---

Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/status-report.md`.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call,
because each shell call starts fresh. `<root>` is `[tool.loom] root`, default `loom/`. Reasons, the BRIEF and the `Next:` order: `${CLAUDE_PLUGIN_ROOT}/references/front-door.md`.
Terms: a bead is one unit of work with a test. A weight class is how much process a request gets.

1. Run `L status --brief` and `L status`. When watch matches no tracked file, say so first and
   propose a `[tool.loom] watch = [...]` line. Run `L metrics` and show its lines first.
2. If `$ARGUMENTS` is empty, ask once what changes for a user when this is done. Offer an open bead from `L bead list --status open`, a loose end, or "something new".
3. Tracker: with no `.beads/` folder and no `tracker = "file"`, offer `tracker = "file"` in
   `.loom.toml` or `bd init --prefix <p> --skip-agents --skip-hooks`. Stop until the owner picks.
4. Name the product behaviour that changes. When the chain would change only loom records, say so in one line.
5. Pick one weight class and state it with a one-line reason:
   - trivial (the diff fits in one sentence, no interface changes): a `chore` bead, claim, close; no BRIEF, REQ, D-entry or verifier. Budget 30 min, about 3 dispatches.
   - normal: the `work-packages` skill; a D-entry only for a question the code cannot settle. Budget 2 h, about 10 dispatches.
   - one-way door (published format, public interface, data migration): `brainstorm`, then `/loom:loom-decide`. Budget 4 h, about 15 dispatches.
6. Write no REQ, D-entry or bead here. Without an owner (headless `claude -p`), follow overnight rules: answers are `provisional (agent)`, and the final report lists every one-way door.
   Process rules (CI, branches, pins, floors) go in `<root>/STANDARD.md`: when the owner names
   the first one, copy `${CLAUDE_PLUGIN_ROOT}/assets/templates/STANDARD.md` there and fill that rule.
7. Run `L trace --html`. End with `Next: <command>`, then the `open:` line the command printed.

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
