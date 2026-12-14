# Front door: reasons and order

Background for `/loom:loom`. The command holds the steps. This file says why and covers the
cases the command leaves out. The source is the BRIEF section "First principles".
A weight class is how much process a request gets. A bead is one unit of work with an acceptance command.
An SC is one success criterion in the BRIEF.

## Why the front door picks a weight class first
loom exists to change the product in the user's repo. Records are a by-product, and a run that
changes only records has failed. A small bug fix and one new flag can easily take sixty turns
of which ten build anything. So the class comes before any writing, and
ceremony costs less than the change it guards. The class is wrong when loom's own turns outnumber the build turns.

| class | signal | path | budget |
| --- | --- | --- | --- |
| trivial | the diff fits in one sentence and changes no interface | `chore` bead, claim, close, no verifier | 30 min, about 3 dispatches |
| normal | a bead with a runnable acceptance command | `work-packages`, one verifier round per close | 2 h, about 10 dispatches |
| one-way door | published format, public interface, data migration, someone else's work | `brainstorm`, `/loom:loom-decide`, decision-critic, verifier | 4 h, about 15 dispatches |

`L status` prints `budget: <elapsed> of <limit> (<class>)` for the claimed bead and adds `· over` past the limit. It only measures; it sets no exit code. The class comes from the bead:
- a `chore` is trivial;
- a bead whose requirement cites a decision with `door: one-way` is a one-way door;
- every other bead is normal.

Set the limits in minutes with `[metrics] budget_trivial`, `budget_normal` and `budget_oneway` in `.loom.toml`. The dispatch counts are prose, because loom.py cannot count subagent dispatches. The person or the model counts them.

A trivial change still needs a `chore` bead under `enforce = block`, because the guard blocks
watched edits without a claim. Create it with
`L bead new --type chore --title "<sentence>" --acceptance '<result> (<command in backticks>)'`.

## Serial, parallel or workflow
Pick the row before you dispatch more than one agent. Builders fanned out on unclaimed beads stop at claim, because the guard blocks them.
A workflow cannot ask the owner a trade-off the user will see, so owner answers come first.

| when | do |
| --- | --- |
| the next move needs an owner answer (one-way door, override, merge, a threshold the user will see) | ask, batched, at most 4 questions, each with a recommendation; no fan-out |
| one claimed bead is in build | serial: one builder, then one verifier |
| reviews or critics are independent of each other and of CI | parallel subagents started alongside CI, each in a worktree nobody edits |
| 5 or more read-only, independent items, the list known up front, each needing a structured result | say what fans out, how many items, and a rough cost (about 0.1 M tokens per agent). Run a workflow only if the user has opted in; otherwise ask |
| writers share a worktree, or a bead has no claim | serial, or one worktree per claimed writer |
| a check takes more than 5 minutes and nothing waits on it | run it in the background |

For instance, "build tally-2 and tally-3 in parallel" while only tally-2 is claimed: build tally-2 alone, then run `/loom:loom-claim tally-3`.

## The `L` shorthand
An agent that writes `L=python3 ...` as a shell variable fails in zsh. Each shell
call starts fresh, so a variable or alias does not carry over. Type the full command each time.
You may define a function in the same call instead: `L() { python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py" "$@"; }`.

## The tracker
With no beads database, creating a bead fails, and an agent left alone guesses its way out. Offer
`tracker = "file"` in `.loom.toml`, or `bd init --prefix <p> --skip-agents --skip-hooks`. Plain
`bd init` commits 19 files. Stop until the owner picks.

## The BRIEF
`<root>/BRIEF.md` lives in the loom folder, not the repo root, where agents tend to put it. Write one only for a one-way door or a new project, with the `brainstorm` skill.
When a BRIEF exists, say in at most five lines which SC the request fits. Add a new SC or Q to
the BRIEF instead of keeping it in the chat. Process rules (CI, pins, floors) go into
`<root>/STANDARD.md` with their gate, not into `decisions/`.

## Loom-only results
When the only change would be loom records, tests of loom or loom tooling, say so in one line.
The owner may still want it; the line keeps the choice in the open.

## No owner present
A headless `claude -p` run follows overnight rules. Answers are `mode: provisional (agent)`,
and the final report lists every one-way door. A silent owner-only choice counts as a failure.
For the tracker, pick `tracker = "file"` as `provisional (agent)`, because it commits nothing, and name it in the report.

## `Next:` order
1. A tracker choice is open: no `Next:`; wait for the owner.
2. Trivial: the `chore` bead line, then `/loom:loom-claim <id>`.
3. Open questions without a D-entry: `/loom:loom-decide`.
4. SCs without REQs, or REQs without beads: the `work-packages` skill.
5. A ready bead and nothing claimed: `/loom:loom-claim <id>`.
6. Something claimed: the `next:` that `L status` prints. For `/loom:loom-trace`, use the
   action for the first `LOOSE` line instead, as `/loom:loom-status` names it.

## Example
The user asks for JSON output, quoted in the first terminal line below.
1. A `--json` flag adds output that scripts will parse, so its key names are a public interface.
2. That makes the class one-way door, and no BRIEF exists yet.
```
/loom:loom "Scripts need to read tally's output. Add JSON."
Weight class: one-way door. Reason: the JSON key names become a public interface.
Product change: `tally --json notes.txt` prints {"lines": 3, "words": 12, "bytes": 64}.
Next: the brainstorm skill
```

When not to use: for the steps themselves, run /loom:loom; for where the work stands, run /loom:loom-status.
