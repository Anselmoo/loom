---
description: Runs one question round and writes each answer as a D-entry with a door and an observable reversal condition. Use when open questions in BRIEF.md need answers, or when the user asks to "record a decision", "add a D-entry", "is this a one-way door", or "link this decision".
argument-hint: "[area or REQ id]"
---
Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/question-round.md`. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`; type it in full in every call, because each shell call starts fresh.
Writes: `<root>/decisions/D-NNN.md`, with critic objections as `review:` lines in it. No REQ, no report file.
Terms: a Q is an open question; a D-entry is one decision file; a one-way door is hard to undo.
| condition | action |
|---|---|
| `answers =` in the `settings:` line of `L status` reads `suggest` or `overnight` | follow references/decide.md; `overnight` ends with `L morning` |
| the code or a confirmed D-entry with no open review already answers the question | drop it; cite that entry |
| a confirmed D-entry has `decision-review-open` | show `L decision-question <D-id>` to the owner; ask for approval |
| the door is one-way, unknown or missing and no research file with a `measured:` result exists | run the research skill (`${CLAUDE_PLUGIN_ROOT}/skills/research/SKILL.md`) first |
| `answers =` reads `ask` and the door is one-way, unknown or missing | draft the proposal as `mode: provisional`, then ask it in the one round of step 5 |
| the door is two-way and a test in the work settles it | decide it as `mode: provisional` with that test; no critic |
| three or more options or criteria | fill `decision-table.md` or `options-matrix.md` from `${CLAUDE_PLUGIN_ROOT}/assets/templates/` |
1. Collect everything that waits for the owner with `L waiting --json`. Add each REQ clause within `$ARGUMENTS` that no command decides yet -> verify: `L waiting` lists them
2. Draft each answer as `<root>/decisions/D-NNN.md` from `${CLAUDE_PLUGIN_ROOT}/assets/templates/decision.md`, `mode: provisional`, with `parents:` set to the D ids it builds on. A one-way door also gets `research:` -> verify: `L trace --json` lists no `research-unmeasured`
3. For one-way doors only, group the drafts and dispatch `decision-critic` once per cluster -> verify: `L clusters <D ids>`.
   Give the critic the D-entry paths and the confirmed entries they could contradict, and nothing of your own reasoning.
   It reads the files first; your reasons would decide what it looks for.
4. Write each objection row into the D-entry it names as `- review: <objection> -> <accepted|rejected|open>`. Keep the row's check in `<objection>`, so the owner can settle it -> verify: `grep -c '^- review:' <root>/decisions/D-NNN.md`
5. Hold **one** round. Ask an `urgent` bundle first, alone. Then go bundle by bundle. Settle open objections first. Show `L decision-question <D-id>` unchanged for each draft. Ask every other item as its direct question. One round may span several prompts -> verify: `L waiting` names only deferred items
   After the owner explicitly accepts an entry, run `L decision-confirm <D-id> --by <owner>`. It refuses when no question was generated, or when the entry changed since -> verify: `grep -n 'review hash' <root>/decisions/<D-id>.md`
6. Name each REQ the decision settles. End with `Next: <command>` (the action /loom:loom-status gives the first `LOOSE` line, else `/loom:loom-claim <id>`), then the `open:` line the command printed -> verify: `L questions --force`
## Red flags
- a file under `<root>/reports/` other than `QUESTIONS.html` and `MORNING.html`
- `parents: —` on a D-entry that extends or overrides another
- a `review:` line with no check in it

| excuse | reality |
|---|---|
| a short summary of the D-entry is easier to read | a summary can drop a reversal trigger or a door; `decision-question` quotes them, and confirm checks it |
| ask each question as it comes up | the owner gets one round: collect `L waiting` first; only an `urgent` bundle goes alone |
| the critic reads the two-way doors too | a two-way door is cheap to undo and a test settles it, so review costs more than it saves |
| a critic report helps the owner | no gate reads it; objections live in the D-entry |
| ask once more to be safe | a confirmed entry already answers; cite it |
| the owner can confirm now and we measure later | the owner then confirms a hypothesis; `decision-question` refuses until the Basis holds a result |
| the critic needs my reasoning for context | it reads the entry and the code first; your reasoning is what it checks, not its input |

| when | read |
|---|---|
| `answers =` is `suggest` or `overnight` | `${CLAUDE_PLUGIN_ROOT}/references/decide.md` |
| a D-entry field or link is unclear | `${CLAUDE_PLUGIN_ROOT}/references/formats.md` |
| 5 or more new D-entries to classify | the fan-out table in `${CLAUDE_PLUGIN_ROOT}/references/front-door.md` |
## Example
```
/loom:loom-decide OUT        (tally's JSON output, two open questions)
Q-01 are the JSON key names public?  one-way: the owner accepts; critic on D-001 alone
D-001 `- review: reversal "if users complain" is not observable; check: grep -n reversal loom/decisions/D-001.md -> accepted`
Q-02 one object per file or a list?  two-way: D-002 `mode: provisional`, no critic
Next: /loom:loom-claim tally-1
```
When not to use: to turn decisions into REQs and beads; use the work-packages skill.
