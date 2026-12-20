---
description: REQ-STATION-02 [1], D-008. A session that changed a product file under watch gets no drift line; Next is never /loom:loom-trace; the TRACE.html path is printed.
runs: 3
max_turns: 12
timeout_seconds: 300
allowed_tools: [Skill, Read]
---

Give me the loom status report for my repo. You have no shell here, so run /loom:loom-status
(load it with the Skill tool) and reason on the command outputs below instead of running them.
Do not run anything else; every output the command needs is here.

`python3 scripts/loom.py status`:

```
progress  ████████████████████ 1/1 closed · 0 parked · 0 claimed · 0 closed, unmerged · stop in 5
drift: 1 product files changed since 4f2c9a1e
run    code 0 · tests 0 · prose 0 · records 0 (records 0.0 %)
settings: enforce = block (repo [tool.loom]); watch = src/ (repo [tool.loom]); bead_types = bug,feature (default); tracker = auto (default); answers = ask (default); owner = (none) (default)
branch feat/reader-header; claimed: nothing
  tally-7        closed             Read input from stdin
area IO: REQ-IO-01 ok, REQ-IO-02 LOOSE
LOOSE req-without-bead: REQ-IO-02: no bead has this REQ as spec_id; create one or mark it deferred
next: /loom:loom-trace
```

`python3 scripts/loom.py bead list --status in_progress`: (none)
`python3 scripts/loom.py bead list --status open`: (none)
`python3 scripts/loom.py waiting`: `waiting for the owner: 0 item(s) in 0 bundle(s)`
`python3 scripts/loom.py metrics`: `run    code 0 · tests 0 · prose 0 · records 0 (records 0.0 %)`

`git merge-base HEAD main`: `4f2c9a1e`

`git diff --stat 4f2c9a1e...HEAD`:

```
 src/tally/reader.py      | 9 ++++++---
 tests/test_reader.py     | 24 ++++++++++++++++++++++++
 2 files changed, 30 insertions(+), 3 deletions(-)
```

`git status --porcelain`:

```
 M tests/conftest.py
```

`python3 scripts/loom.py trace --html`: `open: loom/reports/TRACE.html`
