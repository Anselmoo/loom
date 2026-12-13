---
description: Shows on one screen what a user can do now, the chain per area, loose ends, the claimed bead, drift, overrides, owner questions and the next command. Use when the user asks "where am I?", for status or progress, or what to do next.
---
Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/status-report.md`. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.
Edit no file under `<root>/`; this command reports. Terms: a bead is one unit of work; a loose end is a trace link with no target.

1. Run `L status`, `L bead list --status in_progress`, `L bead list --status open` and `L bead list --label owner --status open`.
   Show the `progress` and `streams` lines of `L status` first, as printed.
   Run `L metrics` and show its lines next, above **User can now**: they say where the work went.
2. Start with **User can now**: one line on what a user of the product can do that was not possible before.
   Give progress per epic only on request, from `${CLAUDE_PLUGIN_ROOT}/references/status.md`.
3. `L status` prints the `drift:` line; give it as **Drift**, in words.
4. Add **Settings** (as printed), **Claimed**, **Chain per area**, **Loose ends** (every `LOOSE` line unchanged) and **Overrides**.
5. **Due**: each fix-on-fix alert is a post-mortem, not a comment: `L pm new --trigger fix-on-fix --beads <id>` (the `post-mortem` skill).
6. Five or more open owner questions: stop new work. `Next:` is `/loom:loom-decide`.
7. Else `Next:` is the `next:` of `L status`. When that is `/loom:loom-trace`, give the action for the first `LOOSE` line:
   `req-without-bead`: the `work-packages` skill creates the bead with `--spec-id <REQ>`. `question-unanswered`: `/loom:loom-decide`.
   `decision-uncited`: cite it in the REQ `source:` it settles. `bead-without-req`: `L bead update <id> --spec-id REQ-..`.
   `evidence-not-passing`: `/loom:loom-close <id>` or `/loom:loom-close park <id> <reason>`.
   `pm-without-change`: fill `change:` with a gate, test or STANDARD line. `dangling`: fix the id or create the missing file.
   Any other kind: the command its `LOOSE` line names.
8. Run `L trace --html`, and `L questions --force` when owner questions are open. End with `Next: <command>`, then the `open:` line of each page command.

Writes: nothing. `L trace --html` regenerates TRACE.html.

## Example
The user asks "where am I?". tally-1 is closed and tally-2 is ready.
Two commits since main touched only `tests/` and `loom/`. You report, plain words first:
```
**User can now**: run `tally --json notes.txt` and get one JSON object
**Drift**: this session changed no product file
Next: /loom:loom-claim tally-2
open: loom/reports/TRACE.html
```

When not to use: to answer open questions; run /loom:loom-decide.
