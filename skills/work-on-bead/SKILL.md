---
name: work-on-bead
description: Explains the path claim, failing before, build, close, one verdict, commit and seal that /loom:loom-claim and /loom:loom-close run, how to build the product change test-first, and when to use amend, park, --spike or close --ci. Use when the user asks to "work on <bead id>", "implement this bead", "claim a bead", "build this bead test-first", "close this bead", or "park this bead".
---

# Work on one bead

A bead is one unit of work with a runnable acceptance command. The commands run the steps; this
skill says why, and how to build the product change test-first.

`L` is shorthand: type `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"` in its place. A bead
exists to change the product, so a diff that touches only loom records has failed. Spend your
turns on the product code, not on loom.

| bead shows | do |
|---|---|
| its acceptance is a test under watch, not written yet | claim with `--spike`, write the test, then claim again |
| the acceptance passes today on purpose (characterization) | claim with `--expect-pass` |
| a bug | fill `${CLAUDE_PLUGIN_ROOT}/assets/templates/repro.md` first: command, input, expected, actual, environment |
| a new criterion before close | `L amend <id> --run "<cmd>" --why "<reason>"`, because amend refuses a closed record |
| the same failure three times | stop and switch to the `debug` skill |
| `git merge-base --is-ancestor main HEAD` exits 1 | rebase on main before close, then run the acceptance again |
| main moved since the claim | rebase onto main, rerun the acceptance |
| CI on the exact commit is the evidence | `L close <id> --ci <URL> --sha <sha> --exit <code>`, values copied from CI |
| verdict PASS or CONCERNS | log any concerns, commit, seal, done; a follow-up bead is the owner's call |
| verdict BLOCKING | one fix, close again, one round on that close; seal waits for it |
| the second close fails, or a second BLOCKING | `L park <id> --reason "<failing lines>"`; add `--owner` when only the owner can decide |

1. Plan in ten lines in the chat. Name what a user types today, where it breaks, the smallest change, the `--predict` files and one `--neighbour` -> verify: `L bead show <id>` matches the plan.
2. Claim (mark the bead yours on this branch) with the plan's values: `/loom:loom-claim <id> --predict <path> --neighbour '<cmd>'` -> verify: `L status` names the bead.
3. The before state fails with a non-zero exit. Claim refuses a passing acceptance, because it proves nothing. A test file that does not exist yet counts, such as pytest's exit 4 -> verify: `grep -A3 '^\[before\]' <root>/evidence/<id>/record.toml` shows an `exit` other than 0.
4. Write the failing test a user would recognise. Make the real call on a small real-looking input. Write the expected value out -> verify: `<test cmd>` exits 1 for the reason the bead names, not an import error.
5. Lock it before building: `L amend <id> --run '<test cmd>' --why test-first`. Close refuses a changed or vanished locked test -> verify: `L amend` exits 0.
6. Build the smallest change to green, where the fault lives. Leave the test alone unless it was wrong, and nearby code unless the fix calls for it. A fix that breaks a neighbour is not a fix -> verify: `<test cmd>`, `<neighbour cmd>` and the module's existing tests exit 0.
7. After each commit read the pace line, which Python computes from git and the record -> verify: `L metrics` prints it; act on the table below.
8. Run the drift check: at least one product source file is in the diff. With only tests, tooling, config or loom records, stop and tell the owner why instead of closing -> verify: `git diff --stat <before.sha>` lists one.
9. When main moved, rebase onto main before close. Merge only a branch that is on top of main -> verify: `git merge-base --is-ancestor main HEAD` exits 0.
10. Close with `/loom:loom-close <id>` in a shell call of its own, at most twice -> verify: `L close <id>` exits 0.
11. Get one verdict: one `verifier` round with the acceptance text, the diff and the evidence folder; a `chore` bead gets none. Commit the evidence right after `L verdict` -> verify: `git log -1 -- <root>/evidence/<id>/verdict.md`.
12. Commit what close saw in a separate shell call, then `L seal <id>` and commit `<root>/evidence/<id>/` -> verify: `L check --bead <id>` exits 0.
13. After merge, `/loom:loom-close` closes the bead in the tracker. Commit the loom records from the main checkout (`git -C <main> ...`), not from the bead's worktree -> verify: `L bead show <id>` shows the new status.

| pace shows | do |
|---|---|
| lead over 20 min | write the first product change now |
| off-scope above 0 | revert the file, or name the reason: `L close <id> --off-scope "<reason>"` |
| test:code over 2 | stop adding tests and build the behaviour |

Wrong `--predict` files: keep building. Close fingerprints the bead's files and prints the rest as `outside_files`; name each surprise file and why in the close report.
Refactor only inside the claimed scope, and only with every test green. Put a wider cleanup in the close report as a candidate bead.
When the fix spreads past the bead's acceptance, park it with a reason, so the owner can split it.

| excuse | reality |
|---|---|
| the test is obvious, so skip the red run | a test not seen red may test nothing |
| one more close will pass | close refuses a third run with exit 2; park, because extra rounds change nothing a user sees |
| I will edit the locked test to reach green | close refuses a changed locked test, override or not; fix the product, or park |
| I can tidy `record.toml` by hand | the script writes it so nobody has to trust a story |

**Red flags**
- a test written after the build, or an amend after it
- a diff with only tests, tooling, config or loom records: tell the owner "this bead changed no product file"
- close and commit in one shell call
- a third close, or a plan or scratch file in a commit
- a file written by a shell command or a commit inside a script: the guard checks neither, so use Edit and a plain commit

| when | read |
|---|---|
| a verdict, CI or guard-limit case needs its rules | `${CLAUDE_PLUGIN_ROOT}/references/close.md` |
| an evidence field is unclear | `${CLAUDE_PLUGIN_ROOT}/references/formats.md` |
| the same failure comes back | `${CLAUDE_PLUGIN_ROOT}/skills/debug/SKILL.md` |

## Files you write
- Product source and its tests, inside the claimed scope.
- Nothing under `<root>/` by hand: claim, amend, close, verdict and seal write the evidence, and you commit it.
- No notes, plans or scratch files in a commit. Keep the plan in the chat and scratch in `/tmp`.

## Example
The user says "work on tally-1" (acceptance `pytest tests/test_json.py -k single`).
- `/loom:loom-claim tally-1 --predict src/tally/cli.py --neighbour 'pytest tests/test_plain.py'` prints `before: exit 4`.
- Test on a 3-line `notes.txt` expects `{"lines": 3, "words": 12, "bytes": 64}`; red: `unrecognized arguments: --json`.
- `L amend tally-1 --run 'pytest tests/test_json.py -k single' --why test-first`, then add `--json` in `src/tally/cli.py`: green, and so is the neighbour.
- `L metrics` pace line: lead 6 min, off-scope 0, test:code 1.2. `/loom:loom-close tally-1` exits 0; PASS.
- Commit the evidence, the change and the test in a separate call; `L seal tally-1`; commit `loom/evidence/tally-1/`.

When not to use: the cause of a failure is unknown after three tries: use the `debug` skill.
