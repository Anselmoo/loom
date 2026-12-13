---
description: Writes the HTML map Brief -> REQ -> D-entry -> bead -> evidence -> post-mortem to reports/TRACE.html and lists every loose end. Use when the user asks to trace the chain, for the trace report, or for TRACE.html.
argument-hint: "[--strict]"
---
`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.
Response template: none, exempt.
A loose end is a link in the trace with no target. A REQ is one requirement with a test.
This command is the HTML report only. It is not another command's `Next:`, because /loom:loom-status gives the action per loose end.

1. Run `L trace --html`, then `L trace $ARGUMENTS`. The first writes `<root>/reports/TRACE.html` (works offline).
   The second prints the matrix and every loose end.
2. Report the counts in one line, then every `LOOSE` line, grouped by kind.
3. Create or edit no file here.
4. End with `Next: /loom:loom-status`, then the `open:` line the command printed.

Writes: nothing by hand. `L trace --html` regenerates TRACE.html, so a hand edit is lost.

## Example
The user runs `/loom:loom-trace --strict` after work-packages wrote three tally REQs and two beads.
1. Both trace commands run; REQ-OUT-03 (plain output unchanged) has no bead yet.
2. You report the counts and the loose end, grouped by kind:
```
3 REQ, 2 D, 2 beads; 1 loose end
req-without-bead: REQ-OUT-03
Next: /loom:loom-status
open: loom/reports/TRACE.html
```

When not to use: to learn the next step or what a user can do now; run /loom:loom-status.
