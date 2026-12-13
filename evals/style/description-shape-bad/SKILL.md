---
name: sample
description: This skill should be used when the owner asks for the open beads.
---

# Count the open beads

Run `L status` and read the line that starts with `open:`.

## Example
```
$ L status
open: 3
```
Report: "Three beads are open."

When not to use: for a closed bead, read its evidence folder instead.
