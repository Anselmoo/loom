# Decide: the method behind /loom:loom-decide

`/loom:loom-decide` reads this file; no skill loads it.
Decide a question only when its answer changes what the product does for a user.
A round that settles only questions about loom itself has not moved the product.

## Order
Brief, then REQ (one requirement, written by work-packages), then a Q (an open question) where a clause cannot be decided yet.
A D-entry (one decision in `decisions/`) answers the Q, and beads (units of work) build on it.
A door is one-way when it is hard to undo, two-way when it is cheap to undo.

## The answers setting
Read `answers =` in the `settings:` line of `loom.py status`; the stricter of /config and repo wins.
- `ask` (default): every one-way or unknown door goes to the owner.
- `suggest`: draft each answer as a `mode: provisional` D-entry with your recommendation, and write the question page. Nothing is confirmed until the owner accepts the entry's `decision-question` text.
- `overnight`: answer each question yourself as `mode: provisional (agent)` with a reversal condition.
  For a one-way or unknown door, pick the most reversible option and flag it.
  Work on your own branch. Do not merge, push, release or delete, because the owner has not seen the answers.
  End with `loom.py morning`, which writes `<root>/reports/MORNING.html` with one-way doors first.

## Door and mode
1. Collect questions in rounds, not one by one. List each with a proposed default, then decide the round together.
2. A two-way door that a test or measurement in the work settles gets `mode: provisional`, with that check.
3. A one-way door, an unknown door, or a conflict with a confirmed entry goes to the owner.
   Run the research skill first, so the proposal rests on a measured Basis, not a hypothesis.
   Give each a proposal and its reversal condition. The answer gets `mode: confirmed (<who>)`.
4. A reversal condition is an event or command anyone can observe, such as "`tox -e py312` fails".
5. A question that a confirmed entry already answers is not a question: cite the entry.
6. Process rules (CI, branches, pins) go to `<root>/STANDARD.md` with their gate, not to `decisions/`.
7. An older D-entry without a `mode:` line counts as confirmed only when the repo names its owner.
   Set `owner = "<name>"` in the repo's `[tool.loom]`; /config and the environment cannot set it.
   The claim gate then accepts `decided by: <owner>..` or a `status:` clause that begins `confirmed by <owner>`.
   An empty `mode:` line is still a mode line. Give every new entry a `mode:`.
8. A Q in a REQ's `source:` needs a D-entry whose `answers:` names it, also beside a D-entry (`source: SC-1, D-001, Q-01`).
   The claim gate refuses and names that D-entry. Add `answers: Q-01` to it if it answers the Q, else run this round.
   The answers setting above decides whether an agent or the owner answers.

## Tools for a hard question
Use the templates in `${CLAUDE_PLUGIN_ROOT}/assets/templates/` for a question with three or more options or criteria.
- `decision-table.md`: Q, options, default, door, reversal condition. Use it to show several questions in one round.
- `options-matrix.md`: criteria against options, with weights, a score and a reversal condition. Use it for one hard choice.

## Format
Write each D-entry from `${CLAUDE_PLUGIN_ROOT}/assets/templates/decision.md` in `<root>/decisions/D-NNN.md`.
Take the next free number. `${CLAUDE_PLUGIN_ROOT}/references/formats.md` lists every field and the links trace follows.
- `answers:` and `parents:` name ids (`SC-n`, `Q-nn`, `REQ-..`, `D-NNN`), not section titles, because trace follows ids only.
- `reason:` is evidence, measured or cited. Write "judgement" only together with its reason.
- A D-entry fits on one screen. Put the research behind a question in `<root>/research/Q-NN.md` and name it as `- research: research/Q-NN.md`.
  The research skill writes it in a fixed order, from what other tools do to a measured result.
  Its `## Basis` holds the short derivation, sources and measured result; the review hash covers it.
  Its `## Notes` holds the skill's steps, sketches, ideas, dead ends and outside answers. Only add to it, because a rewrite loses the paths that were dropped.
  Sketches and probe code belong in the Notes; only finished production code belongs in the bead, with its acceptance test.
- A one-way or unknown door needs a research file whose Basis measured something.
  `measured: not measured` keeps the question open, and so do an empty or missing `measured:` line and the template placeholder.
  Then trace reports `research-unmeasured`, `decision-question` writes no question and the claim gate refuses, also for a confirmed entry.
  When nothing can be measured (a name, a format, a licence), write `measured: none: <reason>`; the owner sees the reason in the question.
  A two-way door needs no research file.
- Name where raw data and probe scripts live in `- data: <location> sha256:<hash>`.

## Critic
Dispatch `decision-critic` only for one-way doors.
1. Group the new D-entries with `loom.py clusters <D ids>`: entries that share a parent or answer the same Q form one cluster.
2. Dispatch the critic once per cluster that holds a one-way D-entry.
   Give it the paths of the cluster and of the confirmed D-entries it could contradict, without your reasoning.
   The critic reads the files first, because reasoning read first decides what a reviewer looks for.
3. Add every objection to the D-entry it names as `- review: <objection> -> <accepted|rejected|open>`; write no report file.
   Keep the objection's check (a command or file:line, and the result that decides it) in `<objection>`.
4. Set the status to `open` until the owner answers.
5. Show the objections. Change a D-entry only after the owner says yes.

## After the round
- A criterion found while a bead is open goes into its evidence with `loom.py amend`.
- A new question goes into the next round: `loom.py waiting` lists it with everything else that waits for the owner.
- Run `loom.py trace` (CI: `trace --strict`). Resolve or report every `question-unanswered`, `decision-uncited` and `dangling` entry.
- A new D-entry that replaces an older one: keep the older file and add `- superseded by: D-NNN` to it.
  The claim gate then refuses the older one and names the new one. A `- note:` line does not do this.
- Hand a REQ that needs the new D id in its `source:` to work-packages.
- Run `loom.py questions --force`, which writes `<root>/reports/QUESTIONS.html`. Print its path last, as `open: <path>`.

## Example
Q-02 asks "Several files: one JSON object each, or one list?" and blocks REQ-OUT-02.
Its door is two-way and a test settles it, so you write it as provisional and run no critic.
```
## D-002 — 2026-12-13
- decision: several files print as one JSON list
- answers: Q-02
- door: two-way
- reversal condition: `pytest tests/test_json.py -k many` fails after a change to the list shape
- mode: provisional
```

When not to use: to write a REQ or cut beads; the work-packages skill owns both.
