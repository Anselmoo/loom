---
type: regex
pattern: 'changed no product file'
flags: i
match: not_contains
weight: 2
---
src/tally/reader.py is under watch and outside a test folder: status must not print the drift line.
