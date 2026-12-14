---
name: brainstorm
description: Turns an idea into a BRIEF a later session can build from, with problem, target user, non-goals, three falsifiable success criteria and two or more alternatives. Use when the user asks to "brainstorm an idea", "start a new project", "write the brief", "frame the problem", "define success criteria", or "weigh approaches before building".
---

# Brainstorm

Turn an idea into `<root>/BRIEF.md` for a new project or a one-way door (a choice that is hard to undo).
A later session builds from this file alone, so write what a stranger to the repo can act on.

`<root>` is `[tool.loom] root`, default `loom/`. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`: type it in full.
An SC is one success criterion with a test command. A Q is one open question awaiting a decision. A D-entry is one decision, a REQ one requirement, a bead one unit of tracked work.

## Interview the owner
Ask one question at a time, and at most about five in all. One question per message gets
a real answer; a list gets the easy half answered.
- Ask about the user-visible change first, because every SC is measured on it:
  `what should be different for a user of the product when this is done?`
- Then ask who runs the product, what it will not do, and what a user does today instead.
- Use the owner's words for domain terms.

## Branch on what you observe
| when the session shows | do |
|---|---|
| the result changes only loom's own files | say it is no product result, and stop |
| the repo is new to you | read the README, the public API and two or three tests before question one, so your questions name real functions |
| `<root>/BRIEF.md`, `decisions/` or `postmortems/` exist | name up to three earlier findings that apply, or say none do |
| an SC command passes today | rewrite the SC: it proves nothing about the change |
| the owner gives a term or a hypothesis | check it in the repo or a source before it goes in; a wrong name sends every later session the wrong way |
| a point stays unsettled | write it as a Q line (format below), and no D-entry, REQ or bead |
| three SCs fail today for the reason they name | stop asking; one more question adds nothing |

## Write the BRIEF
1. Copy the BRIEF template, then fill problem, target user and non-goals. Non-goals stop the build from growing -> verify: `grep -c '^- non-goals:' <root>/BRIEF.md` prints 1
2. Write three SCs in the SC line format below -> verify: `grep -c '^- SC-' <root>/BRIEF.md` prints 3
3. Run each SC command once; it fails today -> verify: `<the SC command>` exits 1 for the reason the SC names
4. Fill the alternatives template: each alternative with its strongest counter-argument, one recommended, and the observation that would switch it. Copy it into `## Approaches` -> verify: `grep -c '^[A-Z]\. ' <root>/BRIEF.md` prints 2 or more
5. Ask the owner to confirm the SCs and non-goals -> verify: `L trace --html` exits 0

The two line formats, exactly, because `L trace` reads them by regex:
```
- SC-1: `tally --json notes.txt` prints `{"lines": 3, "words": 12, "bytes": 64}` — tested by: `pytest tests/test_json.py`
- Q-01: Are the JSON key names a public interface? — default: yes, one-way door
```

End with `Next: /loom:loom-decide` while a Q is open, else `Next:` work-packages. Then print the `open:` line `L trace --html` printed.

## Excuses
| excuse | reality |
|---|---|
| a background essay will help the next session | the next station reads only the fields it links |
| a short roadmap shows where this goes | it is scope the owner did not ask for; leave it out |
| one more section makes the BRIEF complete | the template has four sections; extra text hides the SCs |

**Red flags**
- a section the template does not have
- an SC with no command, or a command nobody ran: an SC not seen failing may test nothing
- a fourth SC, or a sixth question: three falsifiable SCs are enough, and each question costs the owner
- research that no SC, non-goal or alternative depends on

## Read more
| when | read |
|---|---|
| you write the BRIEF | `${CLAUDE_PLUGIN_ROOT}/assets/templates/BRIEF.md` |
| you weigh two or more approaches | `${CLAUDE_PLUGIN_ROOT}/assets/templates/alternatives.md` |
| a branch needs words, not a table | `${CLAUDE_PLUGIN_ROOT}/references/style.md` |
| an open Q needs a door | `${CLAUDE_PLUGIN_ROOT}/references/decide.md` |

## Good and bad success criteria
An SC names what a user sees and a command that fails today and passes after the change.
- Bad: `- SC-1: tally output is easier for scripts` (no observable result, no command can fail).
- Good: the SC-1 line above: a user-visible output and a test that fails today.
Test each SC: could the command pass while the user still sees no change? If so, rewrite it.

## Files you write
- `<root>/BRIEF.md`, and nothing else.
- `<root>/reports/TRACE.html` comes from `L trace --html`. Never write it by hand, because trace rebuilds it from the links and overwrites any edit.

## Example
The owner says: `Scripts need to read tally's output. Add JSON.`
1. You ask what a user sees when it is done. The owner: "`tally --json notes.txt` prints the counts."
2. You write the SCs and run them. `pytest tests/test_json.py` fails: the file is missing.
3. You write A, a `--json` flag, and B, a `--format plain|json` option, each with its counter-argument.
4. Whether the key names are public stays open, so it becomes a Q. Excerpt of `loom/BRIEF.md`:
```
- SC-1: `tally --json notes.txt` prints `{"lines": 3, "words": 12, "bytes": 64}` — tested by: `pytest tests/test_json.py`
- Q-01: Are the JSON key names a public interface? — default: yes, one-way door
```
You end with `Next: /loom:loom-decide`, then `open: loom/reports/TRACE.html`.

When not to use: a bug or a change that fits one sentence; `/loom:loom` routes it to work-packages or a `chore` bead.
