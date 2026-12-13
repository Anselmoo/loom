# Status: progress per epic

`/loom:loom-status` reads this file only on request (formerly the `monitor` skill).
The requests are progress per epic, "what can a user do now" in detail, or a milestone review.

An epic is a group of beads (units of work) that deliver one result.
Progress is a result a user can try, not a count of commits or process steps.
An epic whose beads changed only tests, tooling or loom's own files has no user-visible result yet.
Answer in one short table:

| epic | user-visible result | state | evidence |
|---|---|---|---|
| <epic id and title> | <what a user can do now> | done / in progress / blocked | <evidence path or verdict> |

## Example
The owner asks "What can a user do with tally now?"
| epic | user-visible result | state | evidence |
|---|---|---|---|
| JSON output (tally-1 to tally-3) | `tally --json notes.txt` prints one object | in progress | loom/evidence/tally-1, verdict PASS |
| Last-line fix (tally-4) | `printf 'a\nb' \| tally` counts 2 lines | done | loom/evidence/tally-4, verdict PASS |

When not to use: for the one-screen status and the next command; run /loom:loom-status.
