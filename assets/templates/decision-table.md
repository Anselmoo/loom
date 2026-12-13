# Decision table: Q-<nn> <question>

Rows are criteria, columns are options. Write what each option does on each criterion.

| criterion | A: <option> | B: <option> | C: <option> |
|---|---|---|---|
| <what matters to a user of the product> | <how A does> | <how B does> | <how C does> |
| <cost to undo if wrong> | | | |
| e.g. cost to undo if wrong (Q-01: are the JSON key names public?) | A, keys fixed from 1.0: a rename breaks every script that reads them | B, keys may change: scripts cannot rely on them | - |

- default: <option>, because <evidence: a test, a measurement, a cited source>
- door: <one-way | two-way>  (one-way: published format, public interface, data migration, someone else's work)
- reversal condition: <an observable event that would reopen this question>

## Logic table

A station branches by tables, not prose. Rows are observable conditions, the action is one step.
`python3 scripts/style_check.py --stations <file>` checks the four techniques below.

| bead shows | do |
|---|---|
| <a condition read from a file, an exit code or a command's output> | <the one step it takes> |
| e.g. `L claim` exits 1: the acceptance already passes | stop; report the bead as done before work |
| e.g. `L close` exits 1 for the second time | stop; report the failing lines to the owner |

Steps with the command that proves each one:

1. <step> -> verify: `<command>`
2. e.g. run the new test red -> verify: `pytest tests/test_json.py -k single` exits 1
3. e.g. close the bead -> verify: `python3 scripts/loom.py close tally-1` exits 0

| excuse | reality |
|---|---|
| <what the station tells itself to skip a step> | <what goes wrong if it does> |
| e.g. the test is obvious, so skip the red run | a test not seen red may test nothing |
| e.g. one more close will pass | two closes is the cap; report the numbers |

**Red flags**
- an action cell that says "use judgement"
- a condition that no file or command shows
- a step with no `verify:` command

| when | read |
|---|---|
| <the moment a station needs more> | <the reference file> |
| e.g. a branch needs words, not a table | `references/style.md` |
| e.g. a station needs its role card | `references/roles.md` |
