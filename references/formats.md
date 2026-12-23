# loom record formats

One format per record type. Markdown records are field lines (`- key: value`) that a regex
reads, so `loom.py` and `loom.py trace` link them without a model.

Contents: [Ids](#ids) · [Evidence record additions in 0.2](#evidence-record-additions-in-02) · [Claim](#claim) · [Override](#override) · [Links that `loom.py trace` follows](#links-that-loompy-trace-follows) · [Example](#example)

| Record | Place | Written by | Read by | Template | Kind |
|---|---|---|---|---|---|
| Brief | `<root>/BRIEF.md` | `/loom:loom`, brainstorm | `/loom:loom-decide`, trace | `assets/templates/BRIEF.md` | controlled: SC and Q lines; living: other prose |
| Requirement | `<root>/requirements/<area>.md` | work-packages | work-packages, trace | `assets/templates/requirement.md` | controlled: acceptance clauses; living: statement prose (not hashed yet) |
| Decision | `<root>/decisions/D-NNN.md` | `/loom:loom-decide` | trace, decision-critic, post-mortem | `assets/templates/decision.md` | controlled: decision fields; living: `note:` lines and prose |
| Research | `<root>/research/Q-NN.md` | skill `research`, `/loom:loom-decide`, outside reviewers | decision-critic, `decision-question`, trace | `assets/templates/research.md` | controlled: `## Basis`; living: `## Notes` |
| Bead | tracker, export `<root>/work/beads.jsonl` | work-packages | claim, trace | `L bead new --acceptance ... --spec-id REQ-.. --paths ..` | living |
| Evidence | `<root>/evidence/<bead>/record.toml` | `loom.py claim/open/amend/close/seal/park/verdict` | guard, `check`, trace, verifier | `assets/templates/record.toml` | controlled (written by `loom.py` only) |
| Post-mortem | `<root>/postmortems/PM-NNN.md` | post-mortem | `pm check`, trace, harvest | `assets/templates/postmortem.md` | living |
| Lesson candidates | `<root>/lessons/candidates-<date>.md` | harvest | people | format in `references/harvest.md` | living |
| Claim | `<root>/.state/claims/<branch>.toml` (git-ignored) | `loom.py claim`, `park`, `release` | guard, status | — | state |
| Override | `<root>/overrides.toml` (committed) | `loom.py override` | guard, status | — | controlled (written by `loom.py` only) |
| Blind box | `<root>/boxes/<id>.age` and `<id>.toml` (committed) | `loom.py box pack`, `box open` | `loom.py box check` | format in `references/box.md` | controlled (written by `loom.py` only) |
| Trace report | `<root>/reports/TRACE.html` | `loom.py trace --html` | people | `assets/report-template.html` in `assets/page-frame.html` | generated |
| Trace counts | `<root>/reports/.trace-counts.json` | `loom.py trace --html` | the next `trace --html` | none (JSON: `generated`, `states`, `needs`) | generated |

## Controlled and living text

A **controlled** part is what work is judged against. It is versioned, and the parts the
review hash covers are hashed: a change reopens the owner's confirmation. Agents rely on it
and treat a change as a reopening, not as a correction to apply quietly.
A **living** part changes by nature: notes, prose, logs, dead ends, outside reviewers' answers.
Agents may read it for ideas. It is not an instruction and not evidence, and a change in it
does not reopen anything. The Kind column above marks each record. `state` is local machine
state; `generated` is rebuilt on demand.

## Ids

`SC-n` and `Q-nn` (field lines in the Brief), `REQ-<AREA>-NN` (`### ` header), `D-NNN`
(`## ` header), bead ids from the tracker, `PM-NNN` (file name). A REQ is deferred when its
`release:` or `status:` contains `deferred`.

## Evidence record additions in 0.2

All additive; `loom.py check` reads only `schema`, `expect_pass`, `before.exit`,
`after.exit`, `after.neighbour_exit`, `after.sha`, `after.at`, and `verdict.value`, `at` and `after_at`.

```toml
[before]
branch = "bead/tally-1"     # the branch open ran on; METRICS links the bead's commits through it

[after]
source = "local"            # or "ci"
ci = "<pipeline or job URL>"  # only with source = "ci"
fingerprint = ["src/a.py:<blob>", ...]   # what close saw; the commit hook compares against it
sealed_at = "<ISO time>"    # set by seal
actual_files = ["src/a.py"]  # the bead's files only; fingerprint covers exactly these
outside_files = ["notes.local.json"]  # other changed files: no fingerprint, no [lines], not off-scope

[verdict]                   # the verdict on the current close; written by `loom.py verdict`
value = "PASS"              # or "CONCERNS", "BLOCKING"
sha = "<commit>"
at = "<ISO time>"
after_at = "<[after] at of the close it judged>"

[[verdicts]]                # earlier verdicts, oldest first; a verdict on a new close appends the old one
value = "BLOCKING"

[park]                      # present while parked
reason = "<text>"
at = "<ISO time>"

[[criteria]]                # appended by amend; rerun by close
run = "<command>"
why = "<reviewer objection or measurement>"
before_exit = 1
after_exit = 0
```

One verdict per close: a second `loom.py verdict` on the close `after_at` names exits 2. A verdict
without `after_at` (older records) counts for the current close when its `at` is not earlier than
`[after] at`. Seal refuses a BLOCKING verdict on the current close and a verdict on an earlier close;
a record with no verdict seals.

## Repo settings for check

`base = "<ref>"` in the repo's `[tool.loom]` (repo file only) sets the ref `loom.py check` diffs
against when `--base` is not given. Without `--base`, the first hit wins:
1. `$CI_MERGE_REQUEST_DIFF_BASE_SHA`, then `[tool.loom] base`.
2. The remote HEAD of the only remote that has one; `origin` when several have one.
3. A remote-tracking `main`, else `master`; `origin` first, else the only remote with one.
4. The local `init.defaultBranch`, else `main`, else `master`.

Several remotes at step 2 or 3, none named `origin`, is a refusal, as is no hit at all.
The refusal names `[tool.loom] base` and `--base`. A repo whose only remote is `upstream`, with HEAD at `main`, gets `upstream/main`.

## Claim

```toml
bead = "tally-2"
title = "several files print as one JSON list"
mode = "bead"               # or "spike"
acceptance = "<command>"
beads = ["tally-2", "tally-3"]   # more than one on a merge-train branch
branch = "bead/tally-2"
at = "<ISO time>"
```

## Override

```toml
[[override]]
who = "<owner>"
why = "hotfix: crash on empty input"
expires = "2026-12-12T18:00:00Z"   # required; a date lasts to the end of that day, UTC
paths = ["src/tally/"]               # or branch = "hotfix/*", or scope = "all"
created = "<ISO time>"
```

## Links that `loom.py trace` follows

Brief `SC-n` / `Q-nn` → REQ `source:` → D `answers:` / `parents:` / `superseded by:` → bead `spec_id`
→ evidence `bead` → PM `beads:` / `decision at fault:`.

Loose ends, each reported with the record and the one thing missing:

| Kind | Rule |
|---|---|
| `req-without-bead` | no bead has the REQ as `spec_id`, and the REQ is not deferred |
| `decision-uncited` | no REQ `source:`, D `parents:`, bead (`spec_id`, description, notes) or PM `decision at fault:` names the D |
| `decision-superseded` | a REQ `source:` names a D whose `superseded by:` names another, or a replaced D leads to no D in force. Claim refuses both |
| `question-unanswered` | no D `answers:` names a Q of the Brief |
| `bead-without-req` | a bead of a type in `bead_types` whose `spec_id` names no existing REQ (epics excluded) |
| `evidence-not-passing` | a record without a passing after state (open, parked or failed) |
| `pm-without-change` | a post-mortem whose `change:` is empty |
| `dangling` | a REQ or D that points to an id that does not exist |
| `research-missing` | a D `research:` file, relative to `<root>`, that is missing, outside `<root>`, or without exactly one `## Basis` |
| `research-unmeasured` | a one-way or unknown-door D without a measured research file. Unmeasured: no `research:` line, or a `measured:` that is missing, empty, `not measured`, the placeholder or `none:` without a reason. Claim and `decision-question` refuse too |
| `data-unpinned` | a D `data:` line without `sha256:<64 hex>` |

Each loose end in `loom.py trace --json` has `kind`, `id` and `detail`. A `dangling` entry adds
`target`, the missing id. An `evidence-not-passing` entry adds `state`: `failed`, `open` or `parked`.
Each `matrix` row adds `state` and `missing`. `state` is one of `done`, `progress`, `waiting`,
`deferred` or `broken`, and `missing` lists the ids the row points to that do not exist.
The top level adds `states`, the count of requirements per state.
A requirement is broken when it points to a missing id or a bead's evidence fails.
Otherwise it is deferred, then done (every bead passes), then in progress, then waiting.

An entry from before `mode:` existed has no mode line. With `owner` set in the repo's `[tool.loom]`,
`decided by: <owner>` or a `status:` clause `confirmed by <owner>` confirms it; see `references/decide.md`.

## Example
The owner answers Q-01 of the tally Brief, "Are the JSON key names a public interface?".
`/loom:loom-decide` writes `loom/decisions/D-001.md`; trace follows `answers:` back to Q-01.
```
## D-001 — 2026-03-01
- decision: the JSON keys are `lines`, `words` and `bytes`, fixed from 1.0
- answers: Q-01
- door: one-way
- reversal condition: a 2.0 release note lists a renamed key
- mode: confirmed (owner)
```

### Review and recovery (additive)

A D-entry may carry `- review hash: v2:<SHA-256>` from `decision-confirm`. It covers the
controlled fields (`decision`, `answers`, `rejected alternatives`, `reason`, `door`,
`reversal condition`, `parents`, `research`, `data`, every `review` line) and the `## Basis` of the
research file. A `- research:` path is relative to `<root>`, so the hash holds under coordination.
A `- note:` line, a `- superseded by:` line, the mode and the research `## Notes` are left out. Trace reports
`decision-review-open` when hashed text changes; claim refuses affected decisions.
A bare `<SHA-256>` from before v2 covers the whole entry until the owner confirms again.
The hash is taken over the `decision-question` text itself, so what is hashed is what was shown. A field name with a
space before its colon, and an indented continuation line, count as part of the field. The upgrade is
one-way: a loom version before v2 reads a `v2:` hash as changed, so upgrade every checkout together.
Local recovery checkpoints live at `<root>/.state/checkpoints/` and are not evidence.

Upgrade to the research gate: a one-way D-entry without a measured research file now blocks claims
that depend on it, also when it was confirmed. Add `research/Q-NN.md` with a `measured:` result, or
`measured: none: <reason>`. Adding the line changes the hashed text, so run `decision-question`
and let the owner confirm again.

### Replaced decisions (additive)

Keep a replaced D-entry and add `- superseded by: D-NNN` to it. The line is a pointer, so adding it
reopens no confirmation. Several ids mean the decision was split. A chain is followed to its end.
- A REQ that names the replaced D in `source:` cannot be claimed; the refusal names the D in force.
- A REQ that names the Q needs no edit: the D in force is judged in place of the replaced one.
- A D that replaces one the owner confirmed needs the owner's confirmation too, also behind a two-way door.
- `waiting`, `morning` and the review and research loose ends skip a replaced D.

A `- note: superseded by ..` line is living text and no command reads it; use the field.

When not to use: to run a question round; read `references/decide.md` and run /loom:loom-decide.
