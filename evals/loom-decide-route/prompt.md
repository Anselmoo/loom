---
description: Routing case for /loom:loom-decide (REQ-STATION-01, D-004, D-017). A free-text request to record a hard-to-undo decision must load the command through the Skill tool, never a skill named decide.
tags: [route, decide]
runs: 3
max_turns: 12
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, Edit, Bash, Glob, Grep]
---

We just agreed to move our job queue from Redis to Postgres. Going back would mean rewriting every worker and migrating the queued data, so it is hard to undo. Please record this as a decision, and note what would make us reverse it: queue latency above 200 ms at high load.
