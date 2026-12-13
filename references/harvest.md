# Harvest: sources and candidate format

Read by the harvest skill. The skill reads these sources itself; no agent does it.
A lesson candidate is a rule the owner may adopt; PM-NNN is a post-mortem.

## Sources, in this order
1. `git log <start>..HEAD`, fix and revert commits first.
2. `git diff --stat <start>..HEAD`: did a product file change at all?
3. `<root>/postmortems/PM-*.md`: findings and actions.
4. `<root>/evidence/*/record.toml`: `prediction_miss` above zero, verdicts other than PASS,
   appended `[[criteria]]`, parked beads.
5. New or reversed D-entries in `<root>/decisions/`.
6. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py" trace --json`: the loose ends.
7. Existing lessons in `<root>/lessons/`, to find duplicates.

## Keep a candidate only if it is
- generalisable: it applies beyond this one bead;
- actionable: it names a change to a gate, a station or a habit;
- falsifiable: it names the observation that would refute it;
- evidenced: it cites a path, commit or evidence folder.

## Candidate format
```
### L-candidate: <rule, one imperative sentence>
- gap: expected <...> -> happened <...>
- because: <1-3 contributing factors; systems, not people>
- mechanism: <gate / station / instruction / none yet>
- evidence: <repo + commit, PM or evidence path, date>
- scope: <where it applies>
- falsified-if: <observation that would refute it>
- pattern: unmeasured-claim | scope-too-narrow | rule-not-enforced | record-drift | env-mismatch | process-cost | trust-boundary
```

## Example
PM-001 covers tally-4: it closed on 2026-03-02 with a test of `\n` endings only.
tally-6 fixed it again on 2026-03-09, because `\r\n` files counted one line too many.
```
### L-candidate: Give every acceptance command one input outside the common case.
- gap: expected tally-4 to hold -> happened `\r\n` files miscounted a week later
- evidence: loom/postmortems/PM-001.md, loom/evidence/tally-4, 2026-03-09
- falsified-if: beads with such an input reopen as often as beads without
- pattern: scope-too-narrow
```

When not to use: to adopt a lesson; only the owner does that.
