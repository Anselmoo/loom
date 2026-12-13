---
description: Claims one bead on this branch and opens its evidence with a failing before state, in one step. Use when the person says "claim <id>", "start bead <id>", "/loom:loom-claim", or a ready bead is next.
argument-hint: "<bead id> [--spike] [--beads a,b] [--run CMD] [--neighbour CMD] [--predict PATH ...]"
---

Response template: none, exempt.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call,
because each shell call starts fresh. Why each step exists: the `work-on-bead` skill.
A bead is one unit of work with an acceptance command. To claim it marks it yours on this branch.

1. If `$ARGUMENTS` names no bead, run `L bead list --status open`, ask which one, and stop.
2. Read the bead's title, type and acceptance in that list. With no acceptance command, propose
   one a user would type on real input. Once the owner agrees, set it with
   `L bead update <id> --acceptance '<result> (<command in backticks>)'`.
3. Tell the person the plan in at most ten lines: what a user types today, where it breaks, and
   the smallest change. Add the files you expect to touch (`--predict`) and one behaviour to keep (`--neighbour`).
4. Run `L claim $ARGUMENTS`, adding `--predict` and `--neighbour` from step 3. It claims the bead
   in the tracker, runs acceptance and writes `<root>/evidence/<id>/record.toml`.
5. Claim refuses an acceptance command that already passes, because it proves nothing. Write the
   failing test first. When that test lives under watch, run `L claim <id> --spike`, write the
   test, then run `L claim <id>` again.
6. When the mechanism is unknown, claim with `--spike` alone: edits allowed, watched commits blocked, no record.
7. For a merge-train branch over several closed beads, pass `--beads a,b,c`.
8. End with `Next: build test-first, then /loom:loom-close <id>`.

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
