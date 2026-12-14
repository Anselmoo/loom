# Response: review finding

Used by the `decision-critic` agent: one table row per objection, then one line per entry.
The risk is a plain sentence the owner can follow; the alternative is the exact field line for the
D-entry; the check is a command or file:line with the result that confirms or refutes the objection.

## Shape
| D-entry | line | risk | alternative | check |
|---|---|---|---|---|
| <D id> | <quoted field line> | <observable risk, in plain words> | <one field line to write instead> | <command or file:line> — confirms if <result>; refutes if <result> |
<D id>: accept | accept with changes | do not accept

## Filled example
| D-entry | line | risk | alternative | check |
|---|---|---|---|---|
| D-001 | decision: "keys `lines`, `words`, `bytes`, fixed from 1.0" | if tally later counts characters too, scripts that expect exactly three keys may break | `- decision: keys lines, words, bytes stay from 1.0; new keys may be added` | `grep -n 'new keys' loom/decisions/D-001.md` — confirms if it prints nothing; refutes if the entry already allows new keys |
D-001: accept with changes
