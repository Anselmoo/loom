# Changelog

Each release gets a new number in `.claude-plugin/plugin.json`; Claude Code only offers an
update when that number changes.

## 0.8.0 (2026-12-23)

- feat(box): blind boxes. `loom.py box pack | open | check` encrypts an answer before the work, opens it after the result is committed, and checks in CI that nothing changed. Needs `age`. See `references/box.md`.
- feat(decide): `- superseded by: D-NNN` on a replaced decision. A claim refuses the replaced decision and names the one in force, trace reports `decision-superseded`, and replacing a decision the owner confirmed needs the owner's confirmation. A `- note:` line still has no effect.
- ci(mutation): the nightly mutation run is split over eight jobs and its floor is 75 percent.

## 0.7.0 (2026-12-20)

- feat(trace): TRACE in the new standard, inside the shared page frame (#23)

## 0.6.0 (2026-12-20)

- feat(research): research station and a gate on unmeasured one-way decisions (#22)

## 0.5.0 (2026-12-20)

- feat: owner round, loom-written confirmation questions, controlled text and a worktree hint (#21)

## 0.4.0 (2026-12-18)

- Experimental, opt-in shared coordination repository: `loom.py coordination sync | verify | status` copy a project's brief, decisions, requirements and lessons from a pinned commit of a separate Git repository and record the pin in `loom/coordination.json`. Repositories without `[tool.loom.coordination]` behave as before. See `references/coordination.md`.
- Claim and evidence records store the coordination pin. Hooks keep shared documents read-only, and the commit hook requires a complete snapshot with its configuration.

## 0.3.0 (2026-12-17)

- Add an initial Codex plugin manifest, hook adapter and skill using the shared Loom workflow and guard.
- Add session checkpoints and a read-only recovery command that reconstructs the active bead phase from Git and evidence without replaying acceptance commands.
- Allow explicitly configured generated outputs outside close fingerprints without exempting watched paths or recognized acceptance inputs.
- Improve recovery guidance for edits to locked acceptance tests.
- Detect merge conflict markers in JSONL stores and block affected commits with actionable line numbers.
- Detect tree changes during verification and interrupt the review instead of recording a misleading blocking verdict.
- Require explicit owner re-confirmation when a confirmed decision changes.
- Synchronize Codex plugin versioning with the existing release automation.

## 0.2.0 (2026-12-14)

- `loom.py check` resolves its base instead of assuming `origin/main`: `[tool.loom] base`, a remote HEAD, a remote-tracking main or master, then the local default branch (#4).
- `close` records only the bead's files; other changed files go to `[after] outside_files`, without fingerprint, line count or off-scope count. The `records` metric follows the configured loom root (#4).
- One verifier verdict per close, with earlier verdicts kept in `[[verdicts]]`. `seal` refuses a BLOCKING or stale verdict, `check --require-verdict` needs PASS on the current close, and two BLOCKING verdicts send the bead to the owner (#4).
- An override never unlocks a locked test: `override` and `close` say so. `override` refuses an empty `--who` or `--why` (#4).
- The docs now state that close refuses a third run (#4).
- Station bodies may run to 500 lines. Verifier, decision-critic, commands and skills are reworked: read the work first, a check per finding, a tree check and lock recompute in the verifier, and a missing test counts as a valid before state (#5).
- The `form` table in `references/style.md` is credited to obra/superpowers in `THIRD_PARTY_NOTICES.md` (#5).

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
