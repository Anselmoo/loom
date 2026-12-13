# Process standard

Process rules live here, each with the gate that enforces it: CI, branches, pins, floors.
Product choices are decisions (`<root>/decisions/`), not standard lines (`references/decide.md`, rule 4).
A line without a gate is a wish: name the command or config that fails when it breaks.

## Runtime
- rule: <the interpreter or platform floor, e.g. Python 3.12+>
  - gate: <the check that refuses a lower version>
  - source: <D-NNN or PM-NNN that set it>

## Gates
- rule: <one pipeline step, e.g. lint, type check, tests with a coverage floor>
  - gate: <the command a person types, e.g. `tox -e lint`>
  - source: <D-NNN or PM-NNN>

## Branches and commits
- rule: <e.g. one claim per branch; no push without the owner>
  - gate: <the hook or CI check>
  - source: <D-NNN or PM-NNN>
