---
name: work-packages
description: Writes REQs and small vertical beads from settled decisions, each bead with a REQ link and a runnable acceptance command on real input, after checking that the tracker exists. Use when the user asks to "split this into tasks", "break requirements into beads", "create beads", "cluster into epics", "make an epic", or "plan beads for REQ-..".
---

# Plan REQs and beads

Turn the BRIEF's SCs and settled D-entries into REQs and small vertical beads. Each bead links one REQ and carries an acceptance command a user runs on real input.

`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`. An SC is a success criterion in the BRIEF; a D-entry is one settled decision. A REQ is one requirement with an acceptance command. A bead is one unit of tracked work.

## Branch on what you observe
| when the plan shows | do |
|---|---|
| `L bead list --status open` fails, e.g. `no beads database found` | stop; send the owner to `/loom:loom`, which offers `tracker = "file"` or `bd init`; guess neither |
| an open Q (question) has no D-entry | send it to `/loom:loom-decide` first |
| a REQ is not planned now | give it `release: deferred` |
| a REQ keeps a behaviour unchanged | its acceptance passes today; it is claimed later with `L claim <id> --expect-pass` |
| a bead has no runnable acceptance command | it is a question: create it with label `owner` |
| a bead touches more than 3 top-level folders | split it |
| fewer than 3 beads | no epic; list them flat |
| a gap the owner did not ask about | write a Q for `/loom:loom-decide`, not a REQ |
| `L trace` prints `bead-order-vs-depends-on` | add the edge it prints |

## Steps
1. Run `L bead list --status open` -> verify: it exits 0 and prints a list
2. Write each REQ in `<root>/requirements/<area>.md` from `assets/templates/requirement.md`; its `source:` names the SC and D ids -> verify: `grep -c '^- source:' <root>/requirements/<area>.md` equals the REQ count
3. Cluster by what a user can do afterwards, not by layer or file: one epic per user-visible result -> verify: each bead passes "Size a bead"
4. Put product beads first, because the score is product work merged, not loom records written -> verify: the first table row is a product bead
5. Give each bead an acceptance with exactly one backticked span, the command, since `L claim` runs the first backticked span; the result text has no backticks. Run it once -> verify: it exits non-zero today
6. Show one table: epic | bead | REQ | acceptance | depends on | group -> verify: every `depends on` cell names a bead above it
7. Create beads only on the owner's go, or when the request said "create now" -> verify: the owner's message says so
8. Create each bead from `assets/templates/bead.md` with `L bead new`, filled as in this real call -> verify: `L bead list --status open` lists each new id
   ```
   L bead new --title 'tally --json: one file as one object' --type feature --spec-id REQ-OUT-01 --paths src/tally/ tests/ \
     --acceptance 'one file prints one JSON object (`pytest tests/test_json.py -k single`)' \
     --description "$(cat /tmp/tally-1.md)"
   ```
9. Add each order edge with `L bead dep <later> <earlier>`, then list the order with `L bead list --order dgraph` -> verify: `L bead show <later>` lists the earlier bead
10. Run `L trace` and fix each REQ and bead loose end (a link with no target). Then run `L trace --html` -> verify: `L trace --strict` exits 0

Beads with no blocking edge between them form one parallel group; each may get its own worktree. Give each its own test file, one test file per bead (e.g. `tests/test_tally_1.py`), so parallel branches do not collide. A bead that changes only loom files rides with a product bead, never alone, because a run that changes only loom files has failed. Process work (tools, CI, docs) gets type `chore` and ranks below every product bead.
`L bead new` defaults to `task`, which the default `bead_types` (`bug,feature`) leaves out, so `L trace` asks it for no REQ. Pass `--type bug` or `--type feature` for a product bead; `bead_types` is on the `settings:` line of `L status`.
End with `Next: /loom:loom-claim <first open id>`, then the `open:` line of `L trace --html`.

## Size a bead
A bead is one writer, one session, one behaviour a user can see change. It is too big when it serves more than one REQ.
It is also too big when it touches more than about 5 product files. A third sign: its acceptance needs two commands, or an "and" between two results.
Split it vertically: each slice goes from input to output for one case, through every layer it needs.
"Parse the flag", then "build the dict", then "print JSON" is horizontal. No slice has a user result alone, so none can fail on its own.
Slice by case instead: "one file as one JSON object", then "several files as one list". Each runs through `cli.py` and `count.py`. `--paths <prefix> [<prefix> ...]` names the folders a bead may change. Close exits 2 on a changed file outside them.

## Write the acceptance command
The command runs the product on a real input and checks an output a user would see.
- Bad: `pytest tests/test_json.py -k mocked_counter`. It tests a mock, so it passes with the product broken.
- Good: `pytest tests/test_json.py -k single`, where the test runs `tally --json notes.txt` and reads what it prints.
A flag that only switches on new code, or a check of a log line, also tests nothing a user sees.

| excuse | reality |
|---|---|
| a horizontal slice is quicker to write | it has no user result alone, so it cannot fail on its own |
| I found a gap, so I add a REQ for it | the owner did not ask for it; it becomes a Q |
| a trivial change still deserves a plan | `/loom:loom` gives it one `chore` bead |

**Red flags**
- a bead with two REQs, or an acceptance command with "and" in it

| when | read |
|---|---|
| you write a REQ or a bead | `${CLAUDE_PLUGIN_ROOT}/references/formats.md` |

## Files you write
- `<root>/requirements/<area>.md`, one per area, for the REQs.
- The beads, through `L bead new` into the tracker. No planning notes and no table files; the table goes in your reply.
- `<root>/reports/TRACE.html` comes from `L trace --html`, not from your hand.

## Example
The owner settled D-001 (fixed keys `lines`, `words`, `bytes`) and D-002 (several files as one list).
1. `L bead list --status open` prints a list. You write three REQs in `loom/requirements/out.md`; REQ-OUT-02 reads `- source: SC-1, D-002`.
2. You show the plan, and the owner says "create now":
```
tally-1  REQ-OUT-01  `pytest tests/test_json.py -k single`  depends on: —
tally-2  REQ-OUT-02  `pytest tests/test_json.py -k many`    depends on: tally-1
tally-3  REQ-OUT-03  `pytest tests/test_plain.py`           depends on: —
```
3. You run `L bead new --type feature --spec-id REQ-OUT-01 --paths src/tally/ ...` per bead, then `L bead dep tally-2 tally-1`.
4. `L bead list --order dgraph` puts tally-1 and tally-3 in one parallel group; you end with `Next: /loom:loom-claim tally-1`.

When not to use: a trivial change that fits one sentence; `/loom:loom` gives it one `chore` bead.
