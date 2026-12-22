# loom manual

The details behind the README: how loom proves a result, metrics, parallel work, safety, words and layout.

Contents: [Requirements](#requirements) · [The path](#the-path) · [How it proves the result](#how-it-proves-the-result) · [Run metrics](#run-metrics) · [Parallel beads](#parallel-beads) · [Safety](#safety) · [Words you will see](#words-you-will-see) · [Layout](#layout) · [Develop](#develop)

## Requirements

- Claude Code with plugin support (checked with 2.1.346).
- `python3` 3.12 or newer on the `PATH` Claude Code starts with; standard library only.
- macOS or Linux (Windows only through WSL), and `git`.
- Optional: [age](https://age-encryption.org), only for blind boxes (`references/box.md`).
- Optional: [beads](https://github.com/steveyegge/beads) (`bd`). Without it loom keeps tasks in `<root>/work/store.jsonl`.
- A repo opts in with `.loom.toml`, a `[tool.loom]` table in `pyproject.toml`, or a `loom/` folder.
  Other keys: `root` (default `loom`), `answers` (`ask`, `suggest`, `overnight`), `base` (see `references/formats.md`), `[metrics]`.
- `LOOM_ENFORCE=off` switches loom off for one session.

## The path

| Step | Command | What it writes | What enforces it |
|---|---|---|---|
| 1. Frame | `/loom:loom` (skill `brainstorm`) | `BRIEF.md`: problem, SC-n, Q-nn | trace: Q without D |
| 2. Decide | skill `research`, then `/loom:loom-decide` (method `references/decide.md`, agent `decision-critic`) | `research/Q-NN.md`, `decisions/D-NNN.md` | trace: D cited by nothing, links to missing ids, one-way D on unmeasured research |
| 3. Plan | skill `work-packages` | beads with `--acceptance` and `--spec-id REQ-..` | trace: REQ without bead, bead without REQ |
| 4. Claim | `/loom:loom-claim <id>` | `evidence/<id>/record.toml` (failing before) and the branch claim | guard: no edit under watch without it |
| 5. Build | skill `work-on-bead`, `loom.py amend` for criteria found mid-bead | code, tests | guard: stop reminds while the record is open |
| 6. Close | `/loom:loom-close <id>` (agent `verifier`) | after state, verdict, seal | guard: commit only what close saw; CI `loom.py check` |
| 7. Learn | `/loom:loom-status` (drift, owner questions, fix-on-fix); skills `post-mortem`, `harvest` | `postmortems/PM-NNN.md`, `lessons/candidates-*.md` | `loom.py pm check` |
| any | `/loom:loom-trace` (the report only, not a `Next:` target) | `reports/TRACE.html` | `loom.py trace --strict` |
| any | `/loom:loom-override` | `overrides.toml` | listed by status, expires |

## How it proves the result

- **Before fails.** `claim` and `open` run the acceptance command and refuse one that already passes.
  A test that is green before the change proves nothing.
  Use `--expect-pass` for a characterization.
- **After passes, at a known commit.** `close` reruns acceptance, the neighbour test and
  every criterion appended with `amend`. It records the bead's changed files and a fingerprint of
  their content; other changed files go to `outside_files`. When CI on the exact SHA is the evidence that counts, record that run instead of a local one.
  The command is `close --ci <job> --sha <sha> --exit <code>`.
- **The commit is what was proven.** The commit hook compares the committed blobs with the
  fingerprint. `seal` moves `after.sha` to the commit so the CI gate does not call it stale.
- **Someone else judges.** The `verifier` agent tries to show the evidence does not prove the
  clause; its report is stored verbatim (`loom.py verdict`).
- **CI gate** (one job, no secrets, runs nothing from the record):
  ```bash
  python3 <loom checkout>/scripts/loom.py check --base "$CI_MERGE_REQUEST_DIFF_BASE_SHA" --paths src/ --types bug,feature
  python3 <loom checkout>/scripts/loom.py pm check
  python3 <loom checkout>/scripts/loom.py trace --strict
  python3 <loom checkout>/scripts/loom.py box check   # only with blind boxes; needs the full history
  ```
- **The plugin's own pipeline** is `tox` at the repo root (tox-uv supplies Python 3.12 to 3.15).
  It runs lint, type (ty), tests with coverage on py312..py315, mutation, plugin-validate and chain.
  Coverage and mutation floors live in `ratchets.toml` and may only go up. One env:
  `tox -e py312 -- -k <test name>`.

## Run metrics
`L metrics` shows where a bead's added lines went and how fast the product change started.
Python computes it from git and the evidence record, so it costs no tokens. Close stores it,
and the SessionStart and Stop hooks print it.
```
lines  code 212 · tests 96 · prose 0 · records 18 (records 5.4 %)
run    code 1140 · tests 610 · prose 420 · records 190 (records 8.2 %)
pace   lead 6 min · commits 2 · closes 1 · off-scope 0 · test:code 0.45
```
Categories are path prefixes in the `[metrics]` table of `.loom.toml`. Without one, `records` is the loom root.
A bead's `lines` count only its own files; the `run` line counts every change since the oldest claim.
`L status` and both hooks print a `progress` line (closed beads, a stop every `[metrics] stop_every`) and one `streams` line per claimed worktree.
`L setup --statusline` prints the `~/.claude/settings.json` snippet that shows progress in Claude Code's status line.

## Parallel beads

Beads with no blocking edge form one group. `L bead dep` adds an edge and `L bead list --order dgraph` lists the order.
In the example below, `tally-1` and `tally-3` are one group:
- Each bead runs in its own git worktree on the branch `bead/<id>`. When a checkout already holds another bead's claim, `L claim` prints a note with the `git worktree add .claude/worktrees/<id> -b bead/<id>` command; it never refuses, and loom does not create the worktree.
- Each bead has its own test file, one test file per bead (`tests/test_tally_1.py`), so the branches do not collide.
- Claim and close stay one per bead: each worktree holds its own claim, evidence record and verdict.
- Merges go back one at a time: rebase the branch onto main, rerun the bead's acceptance, merge, then close the bead in main's store.
- `L status` shows the streams: the `progress` line, then one row per worktree claim with a drift mark and an idle mark.

The rules for a merge are in `commands/loom-close.md`; the limits of the guard are in `references/close.md`.

## Safety

- `enforce` decides what the hooks do: `off` silent, `warn` message only, `block` stops the
  action (exit 2). A block names the one command that fixes it.
- The guard leaves paths outside `watch` and the loom folder itself alone. It still blocks paths with a `.git` or `.state` part and git's common dir.
  That covers any checkout and any letter case: git dirs, worktree pointer files and claim folders.
- A claim unlocks edits only when `loom.py claim` wrote it. Claim stores a digest of the claim
  file in the git dir (`<git dir>/loom/claims/`). The guard ignores a claim file whose digest does not match.
- The guard refuses Edit, Write, MultiEdit and NotebookEdit on any path with a
  `.git` or `.state` part (any letter case) and on git's common dir.
  This stops accidental and tool-written claims **from sessions inside a git checkout**.
- Not covered: shell commands, and Claude sessions whose working folder is not a git repo.
  Also not covered: edits of the repo's loom settings (`.loom.toml` / `[tool.loom]`), and edits of
  Claude's own settings files (which can switch hooks off). A claim is a working agreement, not a security boundary.
- The Stop hook blocks at most once in a row (`stop_hook_active`). It blocks again only after the
  watched diff changed, so a bead waiting hours for CI does not nag every turn.
- Overrides are scoped (paths, a branch, or explicitly `--all`), carry who and why, expire, and fail closed.
  An entry without a readable `expires` does not count, because an override without an end would last forever.
  Status lists active and invalid entries; the guard names the override on every action it lets through.
- Configuration order: first the option a person set in `/config`. Then the same options cached by
  the last hook, so commands Claude runs through Bash agree with the hooks. Then the repo's
  `[tool.loom]`, then defaults. `enforce` takes the stricter of `/config` and repo.
  `loom.py status` prints each value with its source.
- Only `open`, `claim`, `amend` and `close` run a command through the shell, and only the
  developer's own acceptance command. `guard`, `check`, `trace` and `seal` do not execute a
  command from a record.
- Local state (`<root>/.state/`: claims, Stop memory) is git-ignored. Overrides and evidence
  are committed and reviewable.

## Words you will see

| Word | Meaning |
|---|---|
| Brief | `<root>/BRIEF.md`: problem, success criteria `SC-n`, open questions `Q-nn` |
| REQ | a requirement, `REQ-<AREA>-NN`, with `source:` and an acceptance command |
| D-entry | a decision, `D-NNN`, with `answers:`, `door:`, `reversal condition:`, `parents:` |
| bead | one unit of work in beads (`bd`); `spec_id` names its REQ |
| claim | the bead this branch or worktree works on (`<root>/.state/claims/`) |
| spike | a claim for a mechanism-first probe: edits allowed, commits of watched files not |
| record | `<root>/evidence/<bead>/record.toml`: before, after, criteria, verdict |
| park | stop work on a bead with a reason; the claim is released, the record kept |
| seal | move a closed record's `after.sha` to the commit that holds exactly what close saw |
| blind box | an encrypted answer, packed before the work and opened after the result is committed |
| watch | path prefixes the guard protects |
| loose end | a record nothing points to, or that points to something missing |
| override | a logged, scoped, expiring exception to the guard |
| fix-on-fix | a `fix:` or `revert:` commit on files a closed bead changed, within 14 days |

## Layout

| Part | What |
|---|---|
| `commands/` | `loom` (front door), `loom-status`, `loom-decide`, `loom-trace`, `loom-claim`, `loom-close`, `loom-override` |
| `agents/` | `verifier`, `decision-critic` (adversarial, read-only tools) |
| `skills/` | `brainstorm`, `research`, `work-packages`, `work-on-bead`, `debug`, `post-mortem`, `harvest`: the method; commands run it |
| `hooks/hooks.json` | SessionStart, UserPromptSubmit, PreToolUse (file tools, Bash), Stop → `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/loom.py guard <event>`; silent in repos that never opted in |
| `scripts/loom.py` | CLI entry; code in `scripts/loomlib/`, tests in `scripts/tests/`; `scripts/make_art.py` rebuilds `assets/loom-art.svg` |
| `assets/` | `report-template.html` (TRACE and flow views), `review-page.html` (questions, morning review), `loom.css`, `loom-art.svg`, `templates/`, `design/` (design handbook, reference pages, a11y audit, critique) |
| `references/box.md` | blind boxes: what they show, the steps, the CI gate |
| `references/formats.md` | every record format, its place, writer and reader, and the trace rules |
| `references/DESIGN.md`, `references/PHILOSOPHY.md` | page design tokens and components; the Selvedge visual philosophy |

No third-party code: TRACE.html draws its graphs with its own script, so it works offline.

## Develop

```
tox                          # lint, type, tests with coverage, plugin-validate, chain (fixture chain)
tox -e py312 -- -k <name>    # one test env, a subset of tests
tox -e mutation              # every mutant (nightly in CI); tox -e eval calls a model
```

The process rules a repo can adopt are in `assets/templates/STANDARD.md`.

No third-party code: TRACE.html draws its graphs with its own script, so it works offline.

## Codex and recovery

Loom's shared Python CLI and repository format are unchanged. The Codex compatibility
manifest is `.codex-plugin/plugin.json`; it selects `hooks/codex.json` and the Codex
workflow skill. The latter routes to the existing skill, command and reviewer text, with
the plugin path and host tool names adapted. See [Codex setup](codex.md) for installation
and verification.

- Configure `generated = ["docs/tree.txt"]` in the repo's loom settings for generated
  outputs. They go to `outside_files`, even if committed. Watched paths, named Python test inputs and predicted
  evidence inputs and files under the loom root remain covered. Do not use this for source
  or other inputs that affect an acceptance command. `check` does not count a generated
  output that changed after close as stale.
- The store reader, `check` and the commit guard reject merge conflict markers with line
  numbers; `status --brief` names the lines but never fails a session start.
- The verifier captures a read-only tree snapshot. An interrupted review gets no verdict,
  does not consume a close, and is retried on a stable worktree. When the other writer
  committed, the report names the paths the new commits changed.
- When close refuses a changed locked test and every lock of that file matches the file at
  `[before] sha`, it names `git checkout <before.sha> -- <file>`; otherwise it asks to
  restore the locked functions, since a whole-file checkout would drop tests locked by amend.
- An owner-confirmed decision can carry a review hash. Show `loom.py decision-question D-NNN`
  to the owner unchanged; it quotes every field the review hash covers, `review:` lines included,
  and the research `## Basis`, so the owner confirms only text they saw.
  For a one-way door it refuses while the Basis holds no `measured:` result (`research-unmeasured`).
  Run `loom.py decision-confirm D-NNN --by <owner>` only after explicit approval; it refuses
  when no question was generated or the entry changed since.
- `loom.py waiting` lists everything that waits for the owner as direct questions, bundled
  by shared D, Q, REQ or bead, with the beads an answer reaches (closed ones too). A bundle
  that blocks the claimed bead is marked urgent. `L status` prints the list.
  Changed entries surface as `decision-review-open` and block claims that depend on them.
- `loom.py checkpoint` writes a local checkpoint for the active claim. `loom.py resume`
  derives the next action from the current sealed claim, evidence and Git state, not a
  transcript. It does not run acceptance, change a claim, or create a verdict.
