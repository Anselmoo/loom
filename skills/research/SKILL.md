---
name: research
description: Researches one open question in a fixed order, from what other tools do to a measured result, and writes it to research/Q-NN.md with a Basis the decision can rest on. Use when /loom:loom-decide is about to draft a D-entry for a one-way door, a number users publish, or a default copied from another tool, when trace reports `research-unmeasured` or `research-missing`, or when the user asks to "research this question", "check what other tools do", or "measure before we decide".
---

# Research

Use this before a decision rests on a claim. A Basis without a measured result is a hypothesis.
Loom refuses to ask the owner to confirm a one-way decision on it.

`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`. The format is
`${CLAUDE_PLUGIN_ROOT}/assets/templates/research.md`. Write one file per question, `<root>/research/Q-NN.md`,
and keep probe scripts under `<root>/research/probes/Q-NN/`.

| question shows | do |
|---|---|
| a one-way or unknown door, or a number users publish (an error, a coverage, a test result) | full depth: every step below |
| a two-way door that a test in the work settles | no research file; the test is the evidence |
| nothing can be measured (a name, a file format, a licence) | steps 1–3, then `measured: none: <reason>` in the Basis |
| another tool's default is the proposed answer | step 3 is not optional: a default is a hypothesis until a probe checks it |

1. Write the question, its door and what the answer changes for a user under `### 1. The question` -> verify: `grep -n '^### 1. The question' <root>/research/Q-NN.md`
2. Read what other tools do, in their code or versioned docs. Fill one table row per tool.
   Its columns: tool, what it does, where it was read (file:line or URL with version), and checked by our probe -> verify: `grep -c '^|' <root>/research/Q-NN.md`
3. Challenge their defaults with a measurement: write each default as a claim the probe of step 5
   can hold or fail. Fill the last column of the table from step 7 -> verify: no row reads `not checked` for the default you propose
4. Write the derivation: the steps from known facts to the claim, each one checkable -> verify: `grep -n '^### 4. Derivation' <root>/research/Q-NN.md`
5. Design the probe before running it: inputs, grid, what result would refute the claim -> verify: the probe file exists under `research/probes/Q-NN/`
6. Run the probe and keep its output beside it -> verify: `sha256sum <root>/research/probes/Q-NN/*` and name the hash in the Basis `data:` line
7. Put the results in a table, one row per case of the grid -> verify: every cell is a number or a count, not a word
8. Write the reading: what the table shows, including what you did not expect -> verify: each statement cites a row of the table
9. Write the consequence for the decision: the option the reading supports and its reversal condition -> verify: the D-entry's `research:` line names this file
10. List the open points: what the probe did not cover, and who can close it -> verify: `grep -n '^### 9. Open points' <root>/research/Q-NN.md`
11. Fill the Basis last from the steps above. It holds the derivation, sources, `measured:` with the probe command, and `data:` with its sha256 -> verify: `L trace --json` lists no `research-unmeasured` for the D-entry

| excuse | reality |
|---|---|
| the established tool does it this way, so it is right | a default is a hypothesis; measure it, as you would your own claim |
| the derivation is clear, measuring adds nothing | a derivation from a wrong premise reads as clear; the probe catches the premise |
| `measured: not measured` with a plan is honest | it is honest and it keeps the question open; the owner confirms results, not plans |
| a summary of the source is enough | a summary can carry a wrong number; read the code or the versioned doc, and cite file:line |
| rewrite the Notes to read cleanly | Notes only grow; a rewrite loses the paths that were dropped |

**Red flags**
- a `measured:` line that restates the derivation instead of a result
- a source without a version, file:line or URL
- a default copied from another tool with `not checked` in the table
- finished production code in the file; a sketch or the probe's core belongs here, the code belongs in a bead

| when | read |
|---|---|
| the Basis and Notes sections are unclear | `${CLAUDE_PLUGIN_ROOT}/assets/templates/research.md` |
| the door or mode of the D-entry is unclear | `${CLAUDE_PLUGIN_ROOT}/references/decide.md` |
| the owner knows the answer and wants a blind test | `${CLAUDE_PLUGIN_ROOT}/references/box.md` |
| a probe needs edits to watched files | `${CLAUDE_PLUGIN_ROOT}/skills/debug/SKILL.md` |

## Files you write
- `<root>/research/Q-NN.md` and its probes under `<root>/research/probes/Q-NN/`, nothing else under `<root>/`.

## Example
tally Q-03 asks "Count a final line without a newline?" and the answer changes every published count.
- step 2: `wc -l` counts newlines, GNU coreutils 9.4 `src/wc.c`; a Python reader counts lines; checked by our probe: holds, fails
- step 3: the `wc -l` default is a claim: "users expect the newline count"
- step 6: `python research/probes/Q-03/count.py samples/` over 40 files: 12 end without a newline
- Basis: `- measured: wc -l reports 12 of 40 files one line short (`python research/probes/Q-03/count.py samples/`)`
- consequence: count the last line; reversal condition `pytest tests/test_count.py -k final` fails

When not to use: the defect has a known symptom and an unknown cause; use the debug skill.
