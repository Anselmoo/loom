---
description: Runs one question round and writes each answer as a D-entry with a door and an observable reversal condition. Use when open questions in BRIEF.md need answers, or when the user asks to "record a decision", "add a D-entry", "is this a one-way door", or "link this decision".
argument-hint: "[area or REQ id]"
---
Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/question-round.md`. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.
Writes: `<root>/decisions/D-NNN.md`, with critic objections as `review:` lines in it. No REQ, no report file.
Terms: a Q is an open question; a D-entry is one decision file; a one-way door is hard to undo.
| condition | action |
|---|---|
| `answers =` in the `settings:` line of `L status` reads `suggest` or `overnight` | follow references/decide.md; `overnight` ends with `L morning` |
| the code or a `mode: confirmed` D-entry already answers the question | drop it; cite that entry |
| `answers =` reads `ask` and the door is one-way, unknown or missing | ask the owner once, proposal first, with the native multiple-choice prompt |
| the door is two-way and a test in the work settles it | decide it as `mode: provisional` with that test; no critic |
| three or more options or criteria | fill `decision-table.md` or `options-matrix.md` from `${CLAUDE_PLUGIN_ROOT}/assets/templates/` |
1. Collect open questions (`L bead list --label owner` too), limited to `$ARGUMENTS`. Write `<root>/decisions/D-NNN.md` per answer from `decision.md`, with `parents:` set to the D ids it builds on -> verify: `L trace --json`
2. For one-way doors only, run `L clusters <D ids>`, dispatch `decision-critic` once per cluster, and write each objection as `- review: <objection> -> <accepted|rejected|open>` -> verify: `L clusters <D ids>`
3. Name each REQ the decision settles. End with `Next: <command>` (the action /loom:loom-status gives the first `LOOSE` line, else `/loom:loom-claim <id>`), then the `open:` line the command printed -> verify: `L questions --force`
## Red flags
- a file under `<root>/reports/` other than `QUESTIONS.html` and `MORNING.html`
- `parents: —` on a D-entry that extends or overrides another

| excuse | reality |
|---|---|
| the critic reads the two-way doors too | a two-way door has a reversal condition; D-009 limits review to one-way doors |
| a critic report helps the owner | no gate reads it; objections live in the D-entry |
| ask once more to be safe | a confirmed entry already answers; cite it |

| when | read |
|---|---|
| `answers =` is `suggest` or `overnight` | `${CLAUDE_PLUGIN_ROOT}/references/decide.md` |
## Example
```
/loom:loom-decide OUT        (tally's JSON output, two open questions)
Q-01 are the JSON key names public?  one-way: the owner accepts; D-001 `- review: a later chars key breaks no script -> accepted`
Q-02 one object per file or a list?  two-way: D-002 `mode: provisional`, no critic
Next: /loom:loom-claim tally-1
```
When not to use: to turn decisions into REQs and beads; use the work-packages skill.
