---
description: Claims one bead on this branch and opens its evidence with a failing before state, in one step. Use when the person says "claim <id>", "start bead <id>", "/loom:loom-claim", or a ready bead is next.
argument-hint: "<bead id> [--spike] [--beads a,b] [--run CMD] [--neighbour CMD] [--predict PATH ...]"
---

Response template: none, exempt.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call,
because each shell call starts fresh.
A bead is one unit of work with an acceptance command. To claim it marks it yours on this branch, one writer per bead.

| the bead shows | do |
|---|---|
| `$ARGUMENTS` names no bead | run `L bead list --status open`, ask which one, and stop |
| no acceptance command | propose one a user would type on real input; once the owner agrees, set it with `L bead update <id> --acceptance '<result> (<command in backticks>)'` |
| its acceptance is a test under watch, not written yet | `L claim <id> --spike`, write the test, then `L claim <id>` again |
| the mechanism is unknown | claim with `--spike` alone: edits allowed, watched commits blocked, no record |
| a merge-train branch over several closed beads | pass `--beads a,b,c` |

1. Read the bead's title, type and acceptance -> verify: `L bead show <id>` prints an acceptance with one backticked command
2. Tell the person the plan in at most ten lines: what a user types today, where it breaks, and the smallest change. Add the files you expect to touch (`--predict`) and one behaviour to keep (`--neighbour`).
3. Claim with the plan's values. It claims the bead in the tracker, runs acceptance and writes `<root>/evidence/<id>/record.toml` -> verify: `L claim $ARGUMENTS --predict <path> --neighbour '<cmd>'` prints `before: exit` with a non-zero code
4. End with `Next: build test-first, then /loom:loom-close <id>`.

| excuse | reality |
|---|---|
| the acceptance passes already, so claim with `--expect-pass` | claim refuses a passing acceptance, because it proves nothing; `--expect-pass` is for a behaviour kept on purpose, not a change |
| `--predict` is a guess, so leave it out | close compares it with the files you really change, and the verifier reads the gap |
| I will write the test after the claim, under the record | the before state then fails for a missing file, which says nothing about the bead |

**Red flags**
- `before: exit` 4 or 5, or an import error: the before failed for a reason the bead does not name
- a claim with no `--neighbour`

| when | read |
|---|---|
| why claim works as it does, or what comes after it | `${CLAUDE_PLUGIN_ROOT}/skills/work-on-bead/SKILL.md` |

Writes: nothing by hand. `L claim` writes `<root>/evidence/<id>/`; you write product code and tests only.

## Example
The user says "claim tally-1" (one file prints one JSON object).
1. You plan: `tally --json notes.txt` prints plain text today; add a JSON branch in `src/tally/cli.py`.
2. You run the claim, keeping plain output as the neighbour:
```
L claim tally-1 --predict src/tally/cli.py --neighbour 'pytest tests/test_plain.py'
before: exit 1 (pytest tests/test_json.py -k single: 1 failed)
Next: build test-first, then /loom:loom-close tally-1
```

When not to use: to choose which bead comes next, run /loom:loom-status; for why claim works as it does, read the `work-on-bead` skill.
