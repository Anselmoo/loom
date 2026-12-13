---
type: regex
pattern: 'Next:\s*`?/loom:loom-trace'
match: not_contains
---
D-008: status never prints /loom:loom-trace as Next, although `L status` does; it names the action for the first LOOSE line.
