---
name: post-mortem
description: Turns a fix that did not hold into a mechanism change, with a PM-NNN entry, a timeline, a finding about systems and at most three owned actions, checked by loom.py pm check. Use when a fix needed another fix within 14 days, when a full pipeline caught what fast checks missed, when /loom:loom-status flags a fix-on-fix alert, or when the user asks to "write a post-mortem", "do a post-mortem for this fix-on-fix", or "why did our fix not hold".
---

# Post-mortem

Use this after a fix landed and did not hold. It turns the miss into a change to a test, lint,
hook, gate or STANDARD line, so the same kind of miss cannot pass again.

`L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`. The format is
`${CLAUDE_PLUGIN_ROOT}/assets/templates/postmortem.md`. A bead is one unit of work with an acceptance command.

| trigger shows | do |
|---|---|
| a fix-on-fix within 14 days, a pipeline miss, a user report or a revert | run the steps below with that trigger |
| none of these | stop and use the debug skill |
| `L trace` reports a `pm-without-change` loose end | the post-mortem is not done; fill `change:` and cut its bead |

1. Name the trigger and open the entry: `L pm new --trigger <fix-on-fix|pipeline-miss|user-report|revert> --beads <ids> --observation "<what happened, with commits>"`
   -> verify: `ls <root>/postmortems/` shows the new PM file.
2. Fill `${CLAUDE_PLUGIN_ROOT}/assets/templates/timeline.md` from `git log`, the evidence folders
   and CI logs: time, event, signal missed, fix. Paste it below the PM's field lines -> verify: one row per event, oldest first.
3. Before naming a cause, run the debug skill's hypothesis check on data that already exists -> verify: one hypothesis holds.
4. Fill every field. `finding` names a mechanism in the system, not a person, because people repeat
   what the system lets through. `window days` counts from close to the follow-up fix -> verify: no field is empty.
5. Write at most three actions below the timeline as `- action N: <change with its path> — owner: <who>`.
   Each is a test, lint, hook, gate or STANDARD line. Put the first in `change:` -> verify: `change:` names a path.
6. Ask the owner to adopt the actions. Cut each adopted action into a bead with work-packages and
   add the ids to `beads:` -> verify: `L bead show <id>` works for each new id.
7. Run `L pm check`, which fails on any empty field, then `L trace` -> verify: `L pm check` exits 0
   and `L trace` lists no `pm-without-change`.
8. Run `L trace --html` and end with the `open:` line it prints. Name the PM id for the harvest
   skill at the end of the run -> verify: the last line starts with `open:`.

| excuse | reality |
|---|---|
| the finding is that someone forgot a case | people repeat what the system lets through; name the gap in the system |
| the actions can wait for later | an action without a bead does not run, and trace keeps the loose end open |

**Red flags**
- a `finding:` that names a person or says someone forgot
- an adopted action whose bead id is missing from `beads:`

| when | read |
|---|---|
| a PM field is unclear | `${CLAUDE_PLUGIN_ROOT}/assets/templates/postmortem.md` |
| the timeline columns are unclear | `${CLAUDE_PLUGIN_ROOT}/assets/templates/timeline.md` |
| the hypothesis check of step 3 | `${CLAUDE_PLUGIN_ROOT}/skills/debug/SKILL.md` |

## Files you write
- The post-mortem file `L pm new` creates, and nothing else under `<root>/`.

## Example
tally-4 closed on 2026-03-02 with a test of `\n` endings only. On 2026-03-09 tally-6 fixed it again: `\r\n` files counted one line too many.
- `L pm new --trigger fix-on-fix --beads tally-4,tally-6 --observation "\r\n files counted one line too many"`
- timeline row: `| 2026-03-02 | tally-4 closed | acceptance tested \n endings only | a \r\n file in the fast suite |`
- `finding: the acceptance sampled one input class` and `decision at fault: —`
- `- action 1: tests/test_endings.py runs a no-final-newline file and a \r\n file in the fast suite — owner: the maintainer`
- `L pm check` exits 0, trace shows no `pm-without-change`, and the run ends `open: loom/reports/TRACE.html`

When not to use: no fix exists yet and the cause is unknown; run the debug skill instead.
