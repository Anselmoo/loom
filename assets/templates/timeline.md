# Timeline: PM-<NNN>

One row per event, oldest first. Paste the filled table below the PM's field lines.

| time | event | signal missed | fix |
|---|---|---|---|
| <ISO time or commit sha> | <what happened> | <what could have shown it earlier> | <test, lint, hook, gate or STANDARD line that catches it> |
| e.g. 2026-03-02 14:10 (a1b2c3d) | bead tally-4 closed, acceptance passed | acceptance tested `\n` endings only | a `\r\n` file in the fast suite |
| e.g. 2026-03-09 09:30 (e4f5a6b) | bead tally-6 fixed `\r\n` files counting one line too many | - | `tests/test_endings.py` |
