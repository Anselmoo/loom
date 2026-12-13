# Changelog

Each release gets a new number in `.claude-plugin/plugin.json`; Claude Code only offers an
update when that number changes.

## 0.1.1 (2026-12-13)

- Plugin icon at `.claude-plugin/icon.png` (1024 px, square).

## 0.1.0 (2026-12-13)

First public release. Earlier versions were private and are not published.

- **Opt-in only.** The hooks act in a git repo that has `.loom.toml`, `[tool.loom]` in
  `pyproject.toml` or a `loom/` folder. In any other repo every hook exits silently and writes
  nothing, also when `scripts/loom.py` is missing.
- **Guard hooks.** SessionStart and UserPromptSubmit add a short status. PreToolUse warns about,
  or with `enforce = "block"` refuses, edits of watched paths and commits of watched files while
  no bead with an open evidence record is claimed. Stop reminds while a claimed record is open.
  An unexpected error is reported and never fails open in silence.
- **Evidence.** `claim` records a failing before, `close` reruns the acceptance command, stores
  a fingerprint of the changed files and a verdict, `seal` moves the record to the commit, and
  `check` is the CI gate. A closed bead leaves two files: `record.toml` and `verdict.md`.
- **Refusals in code.** A third `close` and a second `verdict` exit 2; acceptance tests are
  locked per function; close refuses a changed file outside the bead's paths unless a reason is
  given.
- **Trace and metrics.** `trace` links brief, requirements, decisions, beads, evidence and
  post-mortems and reports loose ends (`--html` writes an offline page). `metrics` splits added
  lines into code, tests, prose and records and shows the pace.
- **Beads.** Works with `bd` or a file store (`<root>/work/store.jsonl`); `bead show`, `dep`,
  `note`, `list --order dgraph` and `park --owner` work on both. Beads with no blocking edge run
  in parallel worktrees.
- **Commands** `loom`, `loom-status`, `loom-decide`, `loom-trace`, `loom-claim`, `loom-close`,
  `loom-override`; **agents** `verifier`, `decision-critic`; **skills** `brainstorm`,
  `work-packages`, `work-on-bead`, `debug`, `post-mortem`, `harvest`.
- **Overrides** carry who, why, scope and expiry, and fail closed.
