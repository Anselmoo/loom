# Codex adapter (initial compatibility implementation)

## Installation

The same checkout ships Claude and Codex compatibility manifests. For Codex, register the
repository as a local plugin using the Codex plugin manager, then review and trust its hooks.
The plugin must be installed in the environment that runs the scripts. It does not request
network access or secrets.

The manifest selects `codex/skills/loom/SKILL.md`, which routes to Loom's shared workflow
and reviewer instructions. It does not assume Claude's slash commands or subagent API.
Independent review uses the host's supported delegation mechanism, only when permitted.
No reviewer results are manufactured if that mechanism is unavailable.

## Configuration

Configure `.loom.toml` exactly as for Claude. The portable environment option
`LOOM_OPTION_<KEY>` is supported alongside the existing Claude options. For explicit Codex
CLI calls, use the plugin root path and set `LOOM_RUNTIME=codex` to keep the native hook option
cache separate.

The Codex adapter maps tool payloads to the same Python guard, including patch additions,
updates, deletions and moves. A patch is checked path by path before it is applied. Shell
commands are still subject to the documented limitations of the shared guard; this is not
a security boundary. User/project hooks are not modified automatically.

## Recovery

The Interrupt and SessionEnd hooks write a local checkpoint if a valid claim exists.
A new session receives the live recovery state. To inspect it by hand:

```bash
LOOM_RUNTIME=codex python3 /path/to/loom/scripts/loom.py resume --json
```

A checkpoint never includes acceptance output or credentials and is not evidence. The
`resume` command reads the current record, checks the claim base and distinguishes building,
stale evidence, review, blocking review, commit/seal and an already sealed state.
A killed process may not run the hook, so recovery also works without a checkpoint.

## Verification boundary

The adapter has automated tests using representative hook payloads. A live Codex plugin
installation, hook trust review, independent verifier dispatch and full interactive
workflow must still be exercised in a separate user-approved project before switching
production repositories to block mode.

Reference: https://developers.openai.com/plugins/build/plugins and the Codex hooks documentation.
