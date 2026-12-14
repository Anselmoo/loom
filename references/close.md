# Close: reasons and the verdict table

Background for `/loom:loom-close` and the `work-on-bead` skill. It gives the reasons behind
the steps; the source is the BRIEF principle "Enough".
A bead is one unit of work. Its verdict is the verifier's PASS, CONCERNS or BLOCKING.
To seal is to move `after.sha` to the commit that holds what close saw.
To park is to stop work on a bead with a reason, keeping its record.

## Why one round per close
Each close gets one verifier round. `L verdict` stores it with `after_at`, the close it judged.
A second verdict on the same close exits 2. A second round tends to overwrite the first
report before any commit, so the finding that mattered is lost. More rounds look careful, but
they cost turns and change nothing a user sees. A new close allows a new verdict; the earlier
one moves to `[[verdicts]]`.

| verdict | what happens | commits |
|---|---|---|
| PASS | commit the change, seal, done | evidence after `L verdict`, change, evidence after seal |
| CONCERNS | log the concerns in the close report, commit, seal, done | same as PASS |
| BLOCKING | report, fix once, close again, one round on that close | evidence after each `L verdict` |
| second BLOCKING | park the bead for the owner | evidence after `L verdict` |

Seal refuses while the current close's verdict is BLOCKING. It also refuses while the last
verdict judged an earlier close, so a fix close needs its own round. A record with no verdict seals (a `chore` bead).
`L check --require-verdict` asks for PASS on the current close.
CONCERNS become a follow-up bead only when the owner says so. The verifier refuses a second
dispatch after CONCERNS, so a second dispatch only wastes a turn.

## The stop rule
At most two `L close` runs per bead. Close refuses a third run with exit 2 and names the park
command: park the bead and tell the owner. The rule holds whatever the argument for one more try,
because "one more" is how a bead reaches five closes. Park, then claim again, resets the count.
The BLOCKING count does not reset. It counts `[[verdicts]]` and `[verdict]` together. At two,
close and verdict refuse with exit 2, because park and claim would otherwise rerun the verifier
until it passes. The owner decides: park with `--owner`, or the owner
records `L override --branch <branch>`, which lets close and verdict through and is stored as
`[close] override`. A paths override does not count.

## What close records
`[after] actual_files` and `fingerprint` hold the bead's files only. That is every file committed
since `before.sha`, plus each uncommitted file that is watched, predicted or under the bead's paths.
An uncommitted file named by the acceptance or a criterion, or under the loom root, counts too. Every other changed file, such as a stray
`notes.local.json` or `tracker-export.jsonl`, goes to `[after] outside_files`. Close prints those
files; they get no fingerprint, no `[lines]` count and no off-scope count. The tracker export
close writes itself counts nowhere.

## Locked tests and overrides
An override lets the guard pass edits and commits. It never unlocks a locked test, because
the lock keeps the builder from weakening the acceptance. `L override --paths` prints a note when
a path covers a locked test. Close's lock refusal names any paths override that covers the file.
The ways out stay the same: restore the test, or park.

## Why commit right after `L verdict`
`L verdict` writes `<root>/evidence/<id>/verdict.md`. A later round overwrites it. Committing the
folder at once keeps every verdict in `git log -p -- <root>/evidence/<id>/verdict.md`.

## Who gets a verifier
Normal and one-way beads get one round per close. A `chore` bead gets none, because its diff fits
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
Each close got its own round, and seal ran only after the PASS on close 2. A second BLOCKING would park the bead.

When not to use: for the steps of a close, run /loom:loom-close; for the build before it, read the `work-on-bead` skill.
