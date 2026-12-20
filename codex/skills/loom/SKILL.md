---
name: loom
description: Plan, claim, resume, review and close beads using Loom when the repository opts in, or when the user explicitly requests Loom.
---

# Loom for Codex

Read the installed plugin directory that contains this skill. Its root is three parents above this SKILL.md's directory (`codex/skills/loom`). Locate the actual root by checking for scripts/loom.py. Use its absolute path for every CLI call and prefix the call with `LOOM_RUNTIME=codex`. Do not assume the variable CLAUDE_PLUGIN_ROOT exists in a normal shell.

- Start with `python3 <plugin-root>/scripts/loom.py status`. If a claim exists, run `resume` and inspect the live diff before doing anything.
- Read the shared `commands/loom.md` to frame work, `skills/research/SKILL.md` to research a question before a one-way decision, `commands/loom-decide.md` to decide, and `skills/work-packages/SKILL.md` to plan beads. Use their references and templates. Interpret Claude slash commands as instructions to read the corresponding command Markdown file, not commands for the shell.
- Follow `commands/loom-claim.md` and `skills/work-on-bead/SKILL.md` for build work. Use the CLI to claim and record the failing acceptance. Do not change locked tests.
- Use `commands/loom-close.md` for close, review, commit and seal. For independent review, use a separate read-only agent only if the user's instructions allow delegation. Give it the shared `agents/verifier.md` (or `agents/decision-critic.md`) and the minimum evidence. Never send the builder's reasoning. If no independent review is possible, state that rather than inventing a verdict.
- If a verifier reports INTERRUPTED, wait for the writer to stop and retry that round; do not spend another close.
- Before a planned interruption, run `checkpoint`. On return, run `resume`. Never reset a claim, redo an acceptance, or seal based on a checkpoint alone.
- Collect owner questions with `waiting --json` and ask them in one round; ask an `urgent` bundle alone. To confirm a decision, show the output of `decision-question D-NNN` unchanged, then, after explicit approval, run `decision-confirm D-NNN --by <owner>` after the critic and objections. A changed confirmed decision needs a new approval.
- Shared station files contain Claude-specific syntax. Adapt tool names, user-question mechanisms and paths to Codex. Keep the process and evidence rules identical.
- No access to external credentials is required. Do not request or read password-vault contents.

When not to use: outside an opted-in repository unless the user requests Loom.
