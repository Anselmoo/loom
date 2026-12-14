---
description: Records a logged, expiring override of the loom guard for one bead, with who, why and until when. Use when the owner asks to override the guard, for an incident hotfix, or for a vendored drop.
argument-hint: "<why> [--paths P ...|--branch NAME|--all] [--hours N|--expires ISO]"
---

Response template: none, exempt.
`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call.
An override is for a moment the chain cannot hold. The guard (the hook that blocks unclaimed edits) names it
on every action it lets through, and status lists it until it ends.

1. Only the owner asks for an override. When you hit a block yourself, report it and its fix
   command, and propose no override, because that would hide the block.
2. Collect what `$ARGUMENTS` lacks, asking once: who (the name to log), why (one sentence a
   reviewer would accept), the bead id, and until when.
3. Scope one bead as `--branch bead/<id>`. Use `--paths` only for files no bead owns,
   such as a vendored drop. Refuse `--all` unless the owner repeats it, because it turns the guard off everywhere.
   An override never unlocks a locked test, because the lock keeps the acceptance honest.
   `--paths` over a locked test prints a note; the ways out stay: restore the test, or park.
4. Expiry: `--hours N` (a few hours) or `--expires 2026-12-12T18:00Z`.
5. Run `L override --who "<who>" --why "<why>" --branch bead/<id> --hours <N>`. It writes
   `<root>/overrides.toml`; commit that file so a reviewer sees it.
6. Report the override in one line. End with `Next: /loom:loom-status`, which lists it until it ends.

Writes: `<root>/overrides.toml` through `L override`. Nothing else.

## Example
The owner says: "Release 1.0 miscounts piped input. Let me patch `src/tally/count.py` on bead tally-4 now, for two hours."
1. You ask once for the name to log; the owner gives it.
2. You scope the override to the bead's branch and run:
```
L override --who "<owner>" --why "hotfix: piped input miscounts lines in 1.0" --branch bead/tally-4 --hours 2
override: branch bead/tally-4 until 2026-03-02T16:00Z (<owner>)
Next: /loom:loom-status
```

When not to use: the guard blocked your own edit: claim the bead with /loom:loom-claim (or `--spike`) instead.
