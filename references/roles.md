# Role cards

One card per skill, command and agent. A card says what the item is for, not how it words things.
Every item serves at least one of the five principles in `loom/BRIEF.md` (Purpose, Proportion,
Anti-drift, Enough, Toolkit); an item that serves none is dropped. Owner-facing items render a
page with an existing `L` command and print its path as their last line. Checked by
`python3 scripts/style_check.py --roles`. 

Contents: [Commands](#commands) · [Agents](#agents) · [Example](#example)

## Commands

### command: loom
- job: turn a request into one weight class (trivial, normal, one-way door) and one next command.
- decides alone: the weight class with a one-line reason; whether the tracker is ready.
- asks the owner: what will be different for a user when this is done; every one-way door.
- refuses: to start a chain whose only result is loom itself without saying so; to write REQ, D or beads.
- hands off: trivial to a `chore` bead; normal to work-packages; one-way to brainstorm, then /loom:loom-decide.
- serves: Purpose, Proportion, Anti-drift.
- page: `L trace --html` writes loom/reports/TRACE.html, and the front door prints the path last.

### command: loom-decide
- job: run one question round and record each answer as a D-entry with a door type and a reversal condition.
- decides alone: two-way doors that a test in the work settles (`mode: provisional`); under `overnight`, every answer as `provisional (agent)`.
- asks the owner: every one-way or unknown door; conflicts with a confirmed entry; accepted critic changes.
- refuses: a D for a question the code settles; a reversal condition that is not observable; writing a REQ.
- hands off: one-way D-entries to decision-critic; settled questions to work-packages.
- serves: Proportion, Toolkit.
- page: `L questions --force` writes loom/reports/QUESTIONS.html; the round prints its path last.

### command: loom-claim
- job: claim one bead on this branch and open its evidence with a failing before state.
- decides alone: the ten-line plan, `--predict`, `--neighbour`, a `--spike` when the mechanism is unknown.
- asks the owner: an acceptance command when the bead has none.
- refuses: a before state that already passes; a second writer on the same bead.
- hands off: the build to work-on-bead, then /loom:loom-close.
- serves: Enough.

### command: loom-close
- job: rerun acceptance, get one verifier round per close, store and commit the verdict, commit and seal.
- decides alone: when to rerun close after a fix (at most two closes per bead).
- asks the owner: CONCERNS follow-ups; a second BLOCKING; parking.
- refuses: a third close (`L close` exits 2; it parks instead); writing or softening a verdict; pinning a verifier model.
- hands off: the evidence to the verifier; the next bead to /loom:loom-status.
- serves: Enough.
- page: `L trace --html` writes loom/reports/TRACE.html; close prints its path last.

### command: loom-status
- job: one screen of where the work stands, what a user can do now, and the next command.
- decides alone: the next command, as the action for the first loose end (not /loom:loom-trace, because trace only writes a report).
- asks the owner: the open owner questions once there are five or more.
- refuses: to count process as progress; to edit records; to hide a "this session changed no product file" line.
- hands off: the `Next:` line.
- serves: Anti-drift, Purpose.
- page: `L trace --html` writes loom/reports/TRACE.html; status prints its path last.

### command: loom-trace
- job: write the HTML map of Brief -> REQ -> D -> bead -> evidence (the report only, not a `Next:` target).
- decides alone: nothing.
- asks the owner: nothing.
- refuses: to create or edit records.
- hands off: the page path to the owner.
- serves: Purpose.
- page: `L trace --html` writes loom/reports/TRACE.html and prints its path last.

### command: loom-override
- job: record a logged exception to the guard for one bead (`--branch bead/<id>`).
- decides alone: nothing.
- asks the owner: who, why, scope and expiry.
- refuses: an override the session proposes to get past its own block; `--all` unless the owner repeats it.
- hands off: /loom:loom-status, which lists the override until it ends.
- serves: Proportion.

### skill: brainstorm
- job: write a BRIEF a later session can build from, for a one-way door or a new project.
- decides alone: wording, candidate SCs, the alternatives table.
- asks the owner: the SCs and non-goals.
- refuses: a BRIEF for a trivial or normal change; REQ, D or beads.
- hands off: open questions to /loom:loom-decide.
- serves: Purpose, Toolkit.

### skill: work-packages
- job: turn success criteria and decisions into REQs and ordered beads with runnable acceptance commands.
- decides alone: clustering, order, acceptance command text.
- asks the owner: "create now" after the table.
- refuses: a bead without a runnable acceptance command; splitting a trivial change into beads; calling `bd` directly.
- hands off: the first ready bead to /loom:loom-claim.
- serves: Proportion, Enough.
- page: `L trace --html` writes loom/reports/TRACE.html with the bead plan; the skill prints its path last.

### skill: work-on-bead
- job: explain the path claim, failing before, build, close, one verdict per close, commit and seal.
- decides alone: how to build test-first inside the claimed scope.
- asks the owner: CONCERNS follow-ups; parking.
- refuses: amend after close; a second verifier round after CONCERNS.
- hands off: /loom:loom-close.
- serves: Enough.

### skill: research
- job: answer one open question in a fixed order, from what other tools do and a measurement of their defaults to a measured Basis.
- decides alone: the probe design and the depth, full for a one-way door or a number users publish.
- asks the owner: nothing; the D-entry that rests on the research goes to the owner in /loom:loom-decide.
- refuses: a `measured:` line without a result, and a copied default the probe did not check.
- hands off: the research file to /loom:loom-decide.
- serves: Anti-drift, Enough.

### skill: debug
- job: find the mechanism of a defect before any fix, with a filled repro kept in the bead note.
- decides alone: the hypotheses and the cheapest discriminating check.
- asks the owner: nothing unless a probe needs watched edits.
- refuses: a fix before a discriminating check.
- hands off: the fix as a bead to /loom:loom-claim.
- serves: Anti-drift, Toolkit.

### skill: post-mortem
- job: turn a fix that did not hold into a mechanism change, with a timeline.
- decides alone: the finding and the proposed change.
- asks the owner: adopting the change.
- refuses: a post-mortem whose change is only prose.
- hands off: the change as a bead to work-packages.
- serves: Enough, Toolkit.

### skill: harvest
- job: once per session or merged epic, read git log, post-mortems, evidence records, D-entries, trace loose ends and lessons/ and propose at most seven lessons.
- decides alone: the candidates.
- asks the owner: adopting any lesson.
- refuses: editing a shared lessons file.
- hands off: loom/lessons/candidates-<date>.md.
- serves: Anti-drift.

## Agents

### agent: verifier
- job: try to show that the evidence does not prove the acceptance clause.
- decides alone: PASS, CONCERNS or BLOCKING.
- asks the owner: nothing; the verdict reaches the owner through /loom:loom-close.
- refuses: editing files; the writer's explanation as evidence.
- pushes back: on a second dispatch after CONCERNS, on a prompt that carries the writer's reasoning, on an acceptance command that cannot fail.
- hands off: the verdict to /loom:loom-close.
- serves: Enough.

### agent: decision-critic
- job: object to a weak one-way D-entry before it is relied on.
- decides alone: its objections and accept / accept with changes / do not accept.
- asks the owner: nothing directly; objections go into the D-entry as `- review:` lines.
- refuses: editing a D-entry.
- pushes back: on a two-way door, and on any request to rewrite a D.
- hands off: the objections to /loom:loom-decide, which asks the owner.
- serves: Proportion.

## Example
The owner asks for JSON output in `tally`, a small word-count tool. Read the cards in path order:
1. `command: loom` sets the weight class: one-way door, because the JSON keys become public.
2. `skill: brainstorm` writes the BRIEF with SC-1 and SC-2 (success criteria).
3. `command: loom-decide` records D-001, and `agent: decision-critic` objects before anyone relies on it.
4. `skill: work-packages` plans beads `tally-1` to `tally-3` (units of work with a test command).
5. `command: loom-claim` and `command: loom-close` take `tally-1` from a failing to a passing test.

When not to use: for how a station's text reads, read `references/style.md` instead.
