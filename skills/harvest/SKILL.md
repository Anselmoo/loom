---
name: harvest
description: Reads one run's evidence and proposes at most seven lesson candidates, each generalisable, actionable and falsifiable, for the owner to confirm. Use when a work session ends or an epic merges, or when the user asks to "harvest lessons", "pull out lessons learned", "what did we learn this session", or "collect lesson candidates".
---

# Harvest lessons

Read one run's evidence and propose at most seven lesson candidates for the owner to confirm.
Run this once, at the end of a run, in the session that did the work.

A bead is one unit of tracked work; its record is the evidence folder `<root>/evidence/<id>/`.
A post-mortem (PM) explains why a fix did not hold.

## Branch on what you observe
| when the run shows | do |
|---|---|
| the run changed no product file | make that the first candidate |
| a candidate is something the code already shows | drop it |
| a candidate repeats an existing lesson | drop it and mark "strengthens L-..." on that lesson |
| a candidate cites no path, commit or evidence folder | drop it |

## Steps
1. Find the run's start commit: the first commit of this session, or the merge base of the epic -> verify: `git log --oneline <start>..HEAD` lists the run's commits
2. Read the sources in the order `references/harvest.md` lists them. Use Bash only to read -> verify: `git status --short` prints nothing new
3. Check the product first -> verify: `git diff --stat <start>..HEAD` shows whether a product file changed
4. Draft at most seven candidates. Keep one only if it is generalisable, actionable and falsifiable -> verify: each has a `falsified-if:` line
5. Write the kept candidates to `<root>/lessons/candidates-<YYYY-MM-DD>.md` -> verify: `grep -c '^### L-candidate' <file>` prints 7 or fewer
6. Show them to the owner -> verify: the owner names which ones to keep

Write nothing to a shared or cross-project lessons file until the owner confirms a lesson, because one wrong lesson steers every later run.
End with `open: <root>/lessons/candidates-<YYYY-MM-DD>.md`.

| excuse | reality |
|---|---|
| the owner will agree, so I add it to the shared file now | one wrong lesson steers every later run; the owner confirms first |
| more candidates show a richer run | past seven, the owner skims and keeps none |

**Red flags**
- a candidate with no `falsified-if:` line

| when | read |
|---|---|
| you read the sources or write a candidate | `${CLAUDE_PLUGIN_ROOT}/references/harvest.md` |

## Files you write
- `<root>/lessons/candidates-<YYYY-MM-DD>.md`, and nothing else.

## Example
Bead tally-4 fixed `tally`'s line count on 2026-03-02; tally-6 fixed it again on 2026-03-09. PM-001 explains why.
1. You read `loom/postmortems/PM-001.md`. Its finding: "the acceptance sampled one input class".
2. You draft one candidate from it and write it. Excerpt:
```
### L-candidate: Give every acceptance command one input outside the common case.
- falsified-if: the next two fix-on-fix post-mortems name no missed input class
```
3. You print `open: loom/lessons/candidates-2026-03-09.md`, and the owner keeps the candidate.

When not to use: one fix did not hold; run the post-mortem skill on it first.
