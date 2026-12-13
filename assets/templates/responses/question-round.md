# Response: question round

Used by `/loom:loom-decide`. Questions the `answers` setting sends to the owner
are asked in the terminal (native choice, proposed answer first); a round of more than five also
writes `loom/reports/QUESTIONS.html`.

## Shape
| id | question (plain) | proposed answer | door | what it blocks | reversal condition |
|---|---|---|---|---|---|
| <Q id> | <one sentence> | <default> | one-way / two-way / unknown (= one-way) | <REQ and bead ids> | <observable event> |

Answer block to paste back:
```
Q-NN: accept | change: <text> | defer
```
Next: <exactly one command>

## Filled example
| id | question (plain) | proposed answer | door | what it blocks | reversal condition |
|---|---|---|---|---|---|
| Q-01 | Are the JSON key names a public interface? | yes: `lines`, `words`, `bytes`, fixed from 1.0 | one-way | REQ-OUT-01, tally-1 | a user script breaks on a renamed key |
| Q-02 | Several files: one object each or one list? | one JSON list | two-way | REQ-OUT-02, tally-2 | `jq` users ask for one object per line |

Answer block to paste back:
```
Q-01: accept
Q-02: accept
```
Next: /loom:loom-decide
