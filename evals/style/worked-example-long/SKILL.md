---
name: sample
description: Sample station for the style self-test. Count the open beads. Use when the owner asks for the open beads.
---

# Count the open beads

Run `L status` and read the first line. Report the number of open beads to the owner.

## Steps
1. Run `L status`.
2. Read the line that starts with `open:`.
3. Say the number in one sentence.

## Example
```
$ L status
open: 3
claimed: 1
parked: 0
closed: 9
sealed: 9
loose ends: 2
overrides: 0
```
Report: "Three beads are open."

When not to use: for a closed bead, read its evidence folder instead.
