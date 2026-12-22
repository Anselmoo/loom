# loom

![loom: question, decision, task, proof](assets/readme-banner.webp)

A coding-agent plugin that makes the agent decide before it builds. Claude Code is the original host; an initial [Codex adapter](references/codex.md) is also included.

loom turns open questions into written decisions (`D-001`, `D-002`, ...), each with the
alternatives it rejected and the condition that would reverse it. Work then starts from a
decision, one task at a time, and a task closes only with a test that failed before and
passes after.

```
question  →  decision  →  task  →  proof
```

## Install

```
/plugin marketplace add Anselmoo/loom
/plugin install loom@loom
```

Needs `python3` 3.12+ and `git`. Opt a repo in with a `.loom.toml` at its root:

```toml
[tool.loom]
watch = ["src/"]     # edits here need a task with a decision behind it
enforce = "warn"     # off | warn | block
```

Repos that never opted in are untouched: the hooks exit silently. loom runs locally and
makes no network calls.

## Use, in this order

| Step | You type | loom does | You get |
|:---:|:---|:---|:---|
| 1 | `/loom:loom "what should change"` | sizes the change: trivial, normal or one-way door | the brief and its open questions `Q-01` ... |
| 2 | `/loom:loom-decide` | answers each question; a critic agent attacks one-way doors | decisions `D-001` ...; page `QUESTIONS.html` |
| 3 | "plan the tasks" | the `work-packages` skill turns decisions into tasks | tasks, each with an acceptance command |
| 4 | `/loom:loom-claim <id>` | runs the acceptance command, which must fail now | the failing test, recorded |
| 5 | (build) | the `work-on-bead` skill keeps the agent on this one task | the change |
| 6 | `/loom:loom-close <id>` | reruns the test; a verifier agent checks the result | a closed task with proof |
| 7 | `/loom:loom-status` | reads where you are | the one command to run next; back to 4 |

Skills start on their own when the step needs them: you type the commands, and in step 3
plain words are enough.

**The picture:** `loom/reports/TRACE.html` shows questions, decisions, tasks and tests as a
graph. Steps 1, 6 and 7 regenerate it and print its path (`open: ...`); `/loom:loom-trace`
draws it on demand. It is a plain HTML file that works offline.

## Example

```
/loom:loom "Scripts need to read tally's output. Add JSON."
```

loom notices the JSON keys become public, so it asks first. `/loom:loom-decide` writes
the answer down:

```markdown
## D-001 — 2026-12-13
- decision: the JSON keys are lines, words and bytes
- answers: Q-01
- rejected alternatives: nested {"counts": {...}}; keys per flag
- reason: scripts read flat keys with one lookup
- door: one-way
- reversal condition: a second output format needs shared keys
- review: "bytes vs chars is ambiguous" -> accepted, documented as bytes
```

Three tasks follow from D-001, and each one closes on its own test.

## Shared coordination (experimental)

Use a separate Git repository for shared decisions, requirements and lessons while
keeping product evidence local. See [the coordination guide](references/coordination.md).

## Blind boxes

Pack an answer before the work, open it after the result is committed. Loom shows that
the box, its rule and the result did not change afterwards; it cannot show that nobody looked. See [the blind box guide](references/box.md).

## More

[references/manual.md](references/manual.md) covers proof, CI gate, parallel tasks, safety
and every term. Record formats are in [references/formats.md](references/formats.md).

MIT licence, see [LICENSE](LICENSE). The station format follows
[obra/superpowers](https://github.com/obra/superpowers) (MIT).
