# Response: close report

Used by `/loom:loom-close` and the `verifier` agent. The verdict comes first and is
never softened.

## Shape
**Verdict**: PASS | CONCERNS | BLOCKING (from the verifier, stored with `loom.py verdict`)
**Bead**: <id> "<title>" — acceptance `<command>`
**Evidence**: before exit <n> at <sha>, after exit <n> at <sha>, neighbour exit <n>, prediction miss <n>
| claim | command | result | why it matters |
|---|---|---|---|
| <one row per claim checked> | | | |
**Findings**: numbered, at most five: what is wrong — file:line — check: `<command>` — confirms if <result>; refutes if <result> — seen: <result>
**Committed**: <commit sha and subject> | not yet, because <reason>
Next: <exactly one command>

## Filled example
**Verdict**: PASS
**Bead**: tally-1 "Print one file's counts as one JSON object" — acceptance `pytest tests/test_json.py -k single`
**Evidence**: before exit 1 at 4c8f8fb, after exit 0 at 9a1e2d3, neighbour exit 0, prediction miss 0
| claim | command | result | why it matters |
|---|---|---|---|
| the before tail is red for the REQ's reason | `grep -A4 '^\[before\]' loom/evidence/tally-1/record.toml` | exit 1, 1 failed | before is red for the right reason |
| the test passes with it | `pytest tests/test_json.py -k single` | 1 passed | matches `after.output` in record.toml |
| plain output is unchanged | `pytest tests/test_plain.py` | 4 passed | the neighbour still holds |
**Findings**: none
**Committed**: 9a1e2d3 feat(cli): add --json for one file (tally-1)
Next: /loom:loom-status
