---
name: debug
description: Finds the mechanism of a defect before any fix, starting from a repro with the smallest failing command, then competing hypotheses and the cheapest discriminating check. Use when the cause of a defect is unknown, when a fix passed its tests but the problem stayed, or when the user asks "why does this fail", "find the cause", "what is the mechanism", "debug this", or "is it the code or the reporting".
---

# Debug: repro first

Use this before a fix exists, to find the mechanism of a defect. The result is one failing
command that becomes the bead's acceptance, so the fix has something to turn green.

`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`. A bead is one unit of work with a runnable acceptance command.

| repro shows | do |
|---|---|
| no command fails today | ask the owner for the input that shows the defect, and stop |
| a probe would edit files under watch | run it inside `/loom:loom-claim <id> --spike`; edits pass, commits of watched files are blocked, no record is written |
| no bead exists for the defect | hand the repro to work-packages |
| the same failure three times without a discriminating check | stop building and run this skill |

1. Fill `${CLAUDE_PLUGIN_ROOT}/assets/templates/repro.md`: steps, expected, actual, environment -> verify: `grep -c '<' repro.md` prints 0.
2. Cut the steps down to the smallest failing command, one line that fails today -> verify: `<cmd>; echo $?` prints a non-zero exit.
3. Name the target observable. Name the proxies not to mistake for it: a status flag, a label, a green test -> verify: both appear in the repro.
4. Write three or more competing hypotheses in the repro's table. Include these three: the
   computation is right and only the reporting is wrong; edge-input handling; scaling or conditioning.
   -> verify: the table has three rows or more.
5. For each hypothesis, write the signature it predicts before you look -> verify: the signature column is full before the result column.
6. Run the cheapest check first: existing outputs, logs, `<root>/evidence/*/`, `git log -p`. Then a
   new run; read or change code last. Revert any `--spike` probe after -> verify: `git status` shows no probe edits.
7. Put an independent reference on the same stratum where one exists. Fill the verdict column -> verify: one row says `holds`.
8. Attach the repro to the bead -> verify: `L bead note <id> "<table or its path>"` exits 0.
9. Make the smallest failing command the bead's acceptance -> verify:
   `L bead update <id> --acceptance '<result> (\`<cmd>\`)'`, then `L bead show <id>` prints it.
10. Claim (mark the bead yours on this branch) without `--spike`, and build with `work-on-bead`.
    Write no fix before this claim, because claim records the failing check that the fix later turns green -> verify: `/loom:loom-claim <id>` reports a failing before.

| excuse | reality |
|---|---|
| the cause is obvious, so skip the hypotheses | one hypothesis finds what you expected; the table finds the mechanism |
| a quick fix first, the repro later | a fix before the claim leaves no failing before, so nothing proves it worked |
| the green test shows it is fixed | a green test may check a proxy; the target observable decides |

**Red flags**
- a hypothesis table with one row, or a result column filled before the signature column
- a probe edit still in the working tree after the check
- a fix written, or `--spike` kept, before the bead has a failing acceptance

| when | read |
|---|---|
| step 1 needs the repro form | `${CLAUDE_PLUGIN_ROOT}/assets/templates/repro.md` |
| the bead is claimed and the fix starts | `${CLAUDE_PLUGIN_ROOT}/skills/work-on-bead/SKILL.md` |
| a probe needs `--spike` explained | `${CLAUDE_PLUGIN_ROOT}/commands/loom-claim.md` |

## Files you write
- The filled repro and hypothesis table go into the bead with `L bead note`, not into a file.
- Then product code and tests, under the claim.

## Example
The user says "`printf 'a\nb' | tally` prints `lines 1`; the last line has no newline. Debug this."
- smallest failing command: `printf 'a\nb' | tally | grep -q '^lines 2'` exits 1
- hypotheses: (a) lines counts newline characters; (b) only the report drops one; (c) the reader cuts the text after the last newline
- cheapest checks: `printf 'a b\nc' | tally` prints `words 3`, so the last line is read and (c) is refuted
- `printf 'a\nb\n' | tally` prints `lines 2`, so (b) is refuted and (a) holds
- `L bead update tally-4 --acceptance 'a last line without newline counts (\`printf ... | grep -q ...\`)'`
- `/loom:loom-claim tally-4` prints `before: exit 1`, and the fix starts in `src/tally/count.py`

When not to use: a fix landed and needed another fix; run the post-mortem skill instead.
