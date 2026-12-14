---
description: Records a logged, expiring override of the loom guard for one bead, with who, why and until when. Use when the owner asks to override the guard, for an incident hotfix, or for a vendored drop.
argument-hint: "<why> [--paths P ...|--branch NAME|--all] [--hours N|--expires ISO]"
---

Response template: none, exempt.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call.
An override is for a moment the chain cannot hold. The guard (the hook that blocks unclaimed edits) names it
on every action it lets through, and status lists it until it ends.
Writes: `<root>/overrides.toml` through `L override`. Nothing else.

| the request shows | do |
|---|---|
| the guard blocked you and the owner did not ask | report the block and its fix command; propose no override, because that would hide the block |
| a change for one bead | scope it as `--branch bead/<id>` |
| files no bead owns, such as a vendored drop | scope it as `--paths <path> ...` |
| `--all`, asked once | refuse; run it only when the owner repeats it, because it turns the guard off everywhere |
| `--paths` over a locked test, to get past close | an override never unlocks a locked test, because the lock keeps the acceptance honest; the command prints a note. Restore the test, or park |
| a bead with two BLOCKING verdicts | only the owner records `--branch bead/<id>` to let close and verdict through; an agent parks with `--owner` instead |

1. Collect what `$ARGUMENTS` lacks, asking once: who (the name to log), why (one sentence a reviewer would accept),
   the bead id, and until when. Expiry is `--hours N` (a few hours) or `--expires 2026-12-12T18:00Z`.
2. Run `L override --who "<who>" --why "<why>" --branch bead/<id> --hours <N>` -> verify: `L status` prints `loom: override active:` with that branch
3. Commit `<root>/overrides.toml` so a reviewer sees it -> verify: `git log -1 -- <root>/overrides.toml`
4. Report the override in one line. End with `Next: /loom:loom-status`, which lists it until it ends.

| excuse | reality |
|---|---|
| the guard blocked me, and an override is faster than a claim | the block says the edit has no claim; claim the bead, because an override hides that gap |
| a whole day is simpler than counting hours | an override lets edits through until it expires; ask for the shortest time that covers the fix |

**Red flags**
- an override the owner did not ask for
- `--all` after a single request

| when | read |
|---|---|
| an override entry's fields or expiry rules are unclear | `${CLAUDE_PLUGIN_ROOT}/references/formats.md` |

## Example
The owner says: "Release 1.0 miscounts piped input. Let me patch `src/tally/count.py` on bead tally-4 now, for two hours."
1. You ask once for the name to log; the owner gives it.
2. You scope the override to the bead's branch and run:
```
L override --who "<owner>" --why "hotfix: piped input miscounts lines in 1.0" --branch bead/tally-4 --hours 2
override recorded in loom/overrides.toml until 2026-03-02T16:00:00Z; status lists it
Next: /loom:loom-status
```

When not to use: the guard blocked your own edit: claim the bead with /loom:loom-claim (or `--spike`) instead.
