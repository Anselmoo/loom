# loom record formats

One format per record type. Markdown records are field lines (`- key: value`) that a regex
reads, so `loom.py` and `loom.py trace` link them without a model.

| Record | Place | Written by | Read by | Template |
|---|---|---|---|---|
| Brief | `<root>/BRIEF.md` | `/loom:loom`, brainstorm | `/loom:loom-decide`, trace | `assets/templates/BRIEF.md` |
| Requirement | `<root>/requirements/<area>.md` | work-packages | work-packages, trace | `assets/templates/requirement.md` |
| Decision | `<root>/decisions/D-NNN.md` | `/loom:loom-decide` | trace, decision-critic, post-mortem | `assets/templates/decision.md` |
| Bead | tracker, export `<root>/work/beads.jsonl` | work-packages | claim, trace | `L bead new --acceptance ... --spec-id REQ-.. --paths ..` |
| Evidence | `<root>/evidence/<bead>/record.toml` | `loom.py claim/open/amend/close/seal/park/verdict` | guard, `check`, trace, verifier | `assets/templates/record.toml` |
| Post-mortem | `<root>/postmortems/PM-NNN.md` | post-mortem | `pm check`, trace, harvest | `assets/templates/postmortem.md` |
| Lesson candidates | `<root>/lessons/candidates-<date>.md` | harvest | people | format in `references/harvest.md` |
| Claim | `<root>/.state/claims/<branch>.toml` (git-ignored) | `loom.py claim`, `park`, `release` | guard, status | — |
| Override | `<root>/overrides.toml` (committed) | `loom.py override` | guard, status | — |
| Trace report | `<root>/reports/TRACE.html` | `loom.py trace --html` | people | `assets/report-template.html` |

## Ids

`SC-n` and `Q-nn` (field lines in the Brief), `REQ-<AREA>-NN` (`### ` header), `D-NNN`
(`## ` header), bead ids from the tracker, `PM-NNN` (file name). A REQ is deferred when its
`release:` or `status:` contains `deferred`.

## Evidence record additions in 0.2

All additive; `loom.py check` reads only `schema`, `expect_pass`, `before.exit`,
`after.exit`, `after.neighbour_exit`, `after.sha` and `verdict.value`, as before.

```toml
[after]
source = "local"            # or "ci"
ci = "<pipeline or job URL>"  # only with source = "ci"
fingerprint = ["src/a.py:<blob>", ...]   # what close saw; the commit hook compares against it
sealed_at = "<ISO time>"    # set by seal

[park]                      # present while parked
reason = "<text>"
at = "<ISO time>"

[[criteria]]                # appended by amend; rerun by close
run = "<command>"
why = "<reviewer objection or measurement>"
before_exit = 1
after_exit = 0
```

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

Brief `SC-n` / `Q-nn` → REQ `source:` → D `answers:` / `parents:` → bead `spec_id`
→ evidence `bead` → PM `beads:` / `decision at fault:`.

Loose ends, each reported with the record and the one thing missing:

| Kind | Rule |
|---|---|
| `req-without-bead` | no bead has the REQ as `spec_id`, and the REQ is not deferred |
| `decision-uncited` | no REQ `source:`, D `parents:`, bead (`spec_id`, description, notes) or PM `decision at fault:` names the D |
| `question-unanswered` | no D `answers:` names a Q of the Brief |
| `bead-without-req` | a bead of a type in `bead_types` whose `spec_id` names no existing REQ (epics excluded) |
| `evidence-not-passing` | a record without a passing after state (open, parked or failed) |
| `pm-without-change` | a post-mortem whose `change:` is empty |
| `dangling` | a REQ or D that points to an id that does not exist |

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

When not to use: to run a question round; read `references/decide.md` and run /loom:loom-decide.
