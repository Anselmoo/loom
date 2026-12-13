---
name: sample
description: Counts the open beads. Use when the owner asks how many beads are open.
---

# Count the open beads

Run `L status` and read the line that starts with `open:`.
Claim refuses a passing before state, because a test that already passes proves nothing.

## Example
```
$ L status
open: 3
```
Report: "Three beads are open."

When not to use: for a closed bead, read its evidence folder instead.
