---
description: Closes a claimed bead with one verifier round per close, a committed verdict, a commit and a seal, or parks it with a reason. Use when the person says "close <id>", "/loom:loom-close", "park this bead", or the build for a claimed bead is done.
argument-hint: "<bead id> [--ci URL --sha SHA --exit N] | park <bead id> <reason>"
---

Response template: `${CLAUDE_PLUGIN_ROOT}/assets/templates/responses/close-report.md`. `L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place in every call. Reasons and the verdict table: `${CLAUDE_PLUGIN_ROOT}/references/close.md`. Terms: the verdict is the verifier's PASS, CONCERNS or BLOCKING. To seal is to move `after.sha` to your commit. To park is to stop a bead with a reason.
Writes: nothing by hand under `<root>/`; the scripts write `<root>/evidence/<id>/` and you commit it.

- **Stop rule.** One verifier round per close, two `L close` runs at most. A BLOCKING fix gets a new test red first and its own round. A failed second close or a second BLOCKING parks the bead for the owner; close refuses a third. After two BLOCKING verdicts, close and verdict refuse until the owner records `L override --branch`. The guard does not check a commit made inside a script or a file written by a shell command.
- **Park.** For `park <id> <reason>`, run `L park <id> --reason "<reason>"`; it keeps the record and releases the claim. Next: `/loom:loom-claim <id>` to resume.

| the run shows | do |
|---|---|
| main moved since the claim | rebase onto main, rerun the bead's acceptance, then merge |
| `loom/work/store.jsonl` conflicts at merge | keep one line per bead id; the newer status wins |

1. Run `L close <id>` at the head to be reviewed, or with CI's own values `--ci <job URL> --sha <sha> --exit <code>`. Exit 1: name what still fails, keep building, stop here -> verify: `L close <id>` exits 0.
2. A `chore` bead gets no verifier: go to step 4. Otherwise dispatch the `verifier` with only the acceptance text, `git diff <before.sha>` and `<root>/evidence/<id>/`; you may recommend opus -> verify: `ls <root>/evidence/<id>/`.
3. If the verifier reports INTERRUPTED, stop and name the changed paths. Retry the same verifier round only when no other writer edits its worktree. Do not close again or store a verdict for an interrupted round.
   Otherwise save its report to `/tmp/verdict-<id>.md`, run `L verdict <id> <PASS|CONCERNS|BLOCKING> --report /tmp/verdict-<id>.md`, commit `<root>/evidence/<id>/` at once. CONCERNS: log them. BLOCKING: fix once, test red first, back to step 1; seal waits for a verdict on the fix close -> verify: `git log -1 -- <root>/evidence/<id>/verdict.md`.
4. Commit exactly what close saw, run `L seal <id>`, commit `<root>/evidence/<id>/`; a change after close blocks the commit -> verify: `L check --bead <id>`.
5. Merge one branch at a time: rebase onto main, rerun the bead's acceptance, merge `--no-ff`, close the bead in main's store -> verify: `git merge-base --is-ancestor main <branch>`.
6. After merge: `L bead close <id> --reason "merged <ref> at <sha>, evidence <root>/evidence/<id>"` and `L release <id>`. Commit these records from the main checkout (`git -C <main> ...`), not the bead's worktree -> verify: `L bead show <id>`.
7. Run `L trace --html`; end with `Next: <command>` from `L status` (for `/loom:loom-trace`, the first `LOOSE` line's action), then the `open:` line it printed -> verify: `L status`.

| excuse | reality |
|---|---|
| the branch is close to main, so merge it as it is | it was proven against another tree; rebase and rerun the acceptance |

**Red flags**
- a merge of a branch that is not on top of main, or two merges in one step

| when | read |
|---|---|
| a verdict, CI or guard-limit case needs its rules | `${CLAUDE_PLUGIN_ROOT}/references/close.md` |

## Example
"close tally-2": the verifier answers CONCERNS, with one finding and its check. You log it and do not rework it.
```
L close tally-2                     -> exit 0
L verdict tally-2 CONCERNS --report /tmp/verdict-tally-2.md; git commit loom/evidence/tally-2/
git commit src/tally/cli.py tests/test_json.py; L seal tally-2; git commit loom/evidence/tally-2/
Next: /loom:loom-claim tally-3
```
When not to use: the acceptance command still fails and you want help finding why: use the `debug` skill, then come back here.
