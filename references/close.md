# Close: reasons and the verdict table

Background for `/loom:loom-close` and the `work-on-bead` skill. It gives the reasons behind
the steps; the source is the BRIEF principle "Enough".
A bead is one unit of work. Its verdict is the verifier's PASS, CONCERNS or BLOCKING.
To seal is to move `after.sha` to the commit that holds what close saw.
To park is to stop work on a bead with a reason, keeping its record.

## Why one round
A bead is done after one verifier round. A second round on the same bead tends to overwrite the
first report before any commit, so the finding that mattered is lost. More rounds look
careful, but they cost turns and change nothing a user sees.

| verdict | what happens | commits |
|---|---|---|
| PASS | commit the change, seal, done | evidence after `L verdict`, change, evidence after seal |
| CONCERNS | log the concerns in the close report, commit, seal, done | same as PASS |
| BLOCKING | report, fix once, close again, one more round | evidence after each `L verdict` |
| second BLOCKING | park the bead for the owner | evidence after `L verdict` |

CONCERNS become a follow-up bead only when the owner says so. The verifier refuses a second
dispatch after CONCERNS, so a second dispatch only wastes a turn.

## The stop rule
At most two `L close` runs per bead. A third close is a loom failure: park the bead and tell the
owner. The rule holds whatever the argument for one more try, because "one more" is how a bead
reaches five closes. Close does not refuse a third run yet, so the rule lives in prose.

## Why commit right after `L verdict`
`L verdict` writes `<root>/evidence/<id>/verdict.md`. A later round overwrites it. Committing the
folder at once keeps every verdict in `git log -p -- <root>/evidence/<id>/verdict.md`.

## Who gets a verifier
Normal and one-way beads get one round. A `chore` bead gets none, because its diff fits
in one sentence. The verifier gets only the acceptance text, the diff and the evidence folder.
The writer's reasoning is not evidence, and the verifier refuses a prompt that carries it.
The verifier runs on the session's model; close may recommend opus but pins none.

## CI evidence
Use `L close <id> --ci <job URL> --sha <sha> --exit <code>` when CI on the exact commit is what
counts. Copy the values from CI, not from a local run, because a local result is not that commit's evidence.

## What the guard does not check
The edit guard judges the tool call it sees. Two cases slip through, so plan for them:
- A commit made inside a script is not checked by the edit guard. The guard reads the Bash command line, not what a script runs. Commit by hand in its own shell call.
- A file written by a shell command (`echo`, `tee`, a redirect, a script) is not checked by the edit guard either. Write files with the Edit and Write tools, so the claim and the watch paths apply.

A bead whose acceptance is a test file needs a role that may write code, even when the product change is text. Example: `tally-4` rewords the `--json` help text, and its acceptance is `pytest tests/test_help.py`. The test file under `tests/` is code, so a text-only role cannot write it and the bead cannot start. Give the bead to a role that may write code.

## Merging parallel branches
Beads with no blocking edge run in their own worktrees on `bead/<id>`. Merge one branch at a time: rebase onto main, rerun the bead's acceptance, merge `--no-ff`, close the bead in main's store. A merge can change what the next branch's acceptance sees, so a second branch is rebased only after the first is in. In `loom/work/store.jsonl` a conflict keeps one line per bead id, and the newer status wins.

## Example
Bead `tally-2` (several files print as one JSON list), acceptance `pytest tests/test_json.py -k many`.
1. Close 1: the verifier returns BLOCKING, because no test passes two files. You run `L verdict`, then commit the evidence.
2. You add the two-file case and fix `src/tally/cli.py`.
3. Close 2: the verifier returns PASS. You run `L verdict`, commit the evidence, commit the change, run `L seal`, commit the evidence.
```
$ git log --oneline -- loom/evidence/tally-2/verdict.md
4c1e9a2 tally-2: verdict PASS
91b07d3 tally-2: verdict BLOCKING
```
A second BLOCKING would park the bead with the owner instead of a third close.

When not to use: for the steps of a close, run /loom:loom-close; for the build before it, read the `work-on-bead` skill.
