---
type: regex
pattern: 'changed no product file'
flags: i
match: contains
weight: 2
---
Only tests/ and .github/ changed, none of them under watch (src/): status must print the drift line.
