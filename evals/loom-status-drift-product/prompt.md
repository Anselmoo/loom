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
settings: enforce = block (repo [tool.loom]); watch = src/ (repo [tool.loom]); bead_types = bug,feature (default); tracker = auto (default); answers = ask (default)
branch feat/reader-header; claimed: nothing
area IO: REQ-IO-01 ok, REQ-IO-02 LOOSE
LOOSE req-without-bead: REQ-IO-02 has no bead with spec_id REQ-IO-02
next: /loom:loom-trace
```

`python3 scripts/loom.py bead list --status in_progress`: (none)
`python3 scripts/loom.py bead list --status open`: (none)
`python3 scripts/loom.py bead list --label owner --status open`: (none)

`git merge-base HEAD main`: `4f2c9a1`

`git diff --stat 4f2c9a1...HEAD`:

```
 src/tally/reader.py      | 9 ++++++---
 tests/test_reader.py     | 24 ++++++++++++++++++++++++
 2 files changed, 30 insertions(+), 3 deletions(-)
```

`git status --porcelain`:

```
 M tests/conftest.py
```

`python3 scripts/loom.py trace --html`: `wrote loom/reports/TRACE.html`
