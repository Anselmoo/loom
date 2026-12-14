---
description: Writes the HTML map Brief -> REQ -> D-entry -> bead -> evidence -> post-mortem to reports/TRACE.html and lists every loose end. Use when the user asks to trace the chain, for the trace report, or for TRACE.html.
argument-hint: "[--strict]"
---
`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.
Response template: none, exempt.
A loose end is a link in the trace with no target. A REQ is one requirement with a test.
This command is the HTML report only. It is not another command's `Next:`, because /loom:loom-status gives the action per loose end.
Writes: nothing by hand. `L trace --html` regenerates TRACE.html, so a hand edit is lost.

| the run shows | do |
|---|---|
| `L trace --strict` exits 1 | report the loose ends; the exit marks them, the command did not fail |
| no `LOOSE` line | report `0 loose ends` after the counts |
| the user asks how to fix a loose end | point to /loom:loom-status, which gives the action per kind |

1. Run `L trace --html`. It writes `<root>/reports/TRACE.html`, which works offline -> verify: `L trace --html` prints an `open:` line
2. Run `L trace $ARGUMENTS`. It prints the counts, the matrix and every loose end -> verify: `L trace $ARGUMENTS` prints a first line that starts with `trace:`
3. Report the counts in one line, then every `LOOSE` line, grouped by kind. Create or edit no file here.
4. End with `Next: /loom:loom-status`, then the `open:` line the command printed.

| excuse | reality |
|---|---|
| the loose end has an obvious fix, so make it here | this command reports; /loom:loom-status names the action, and the station it names makes the fix |
| TRACE.html shows a wrong line, so edit the page | the next `L trace --html` writes it again; fix the record it reads |

**Red flags**
- a file created or edited during this command
- a `Next:` other than /loom:loom-status

| when | read |
|---|---|
| a link kind, or what trace follows from one record to the next, is unclear | `${CLAUDE_PLUGIN_ROOT}/references/formats.md` |

## Example
The user runs `/loom:loom-trace --strict` after work-packages wrote three tally REQs and two beads.
1. Both trace commands run; REQ-OUT-03 (plain output unchanged) has no bead yet, so `--strict` exits 1.
2. You report the counts and the loose end, grouped by kind:
```
3 REQ, 2 D, 2 beads; 1 loose end
req-without-bead: REQ-OUT-03
Next: /loom:loom-status
open: loom/reports/TRACE.html
```

When not to use: to learn the next step or what a user can do now; run /loom:loom-status.
