# Response: review finding

Used by the `decision-critic` agent, one block per objection. The plain sentence comes
first, so the owner can follow it; the exact wording for the D-entry is folded under it.

## Shape
### <D id> — <plain title, a few words>
- risk: high | medium | low
- what it means: <one plain sentence a non-programmer can follow>
- objection: <what is wrong, with the record or code line it rests on>
- proposed change: <plain sentence>
- exact wording: <the field-line text to put into the D-entry>
- conflicts with: <D ids> | none

## Filled example
### D-001 — the JSON keys cannot grow without breaking scripts
- risk: medium
- what it means: if tally later counts characters too, scripts that expect exactly three keys may break.
- objection: D-001 fixes `lines`, `words`, `bytes` from 1.0 and says nothing about adding a key.
- proposed change: promise that existing keys stay; new keys may appear.
- exact wording: `- decision: keys lines, words, bytes stay from 1.0; new keys may be added`
- conflicts with: none
