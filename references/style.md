# Style guide

Write every skill, command and agent to this guide. Check a file with
`python3 scripts/style_check.py <path>` and its length with `--length`. Each problem prints as
`<path>:<line>: <rule>: <detail>`. The rule name in that line is the heading here.

Contents: [Voice](#voice) · [long-sentence](#long-sentence) · [banned-word](#banned-word) · [glossary](#glossary) · [when-not-to-use](#when-not-to-use) · [worked-example](#worked-example) · [length](#length) · [form](#form) · [code-fence](#code-fence) · [agents](#agents) · [Modal verbs](#modal-verbs) · [Scope of the check](#scope-of-the-check) · [running-example](#running-example) · [generic](#generic) · [Example](#example)

## Voice
- Write to the agent in the second person and the imperative: "Run the check", not "The check is run".
- Use plain English. Prefer a short common word to a long rare one.
- Say what to do, then why, in that order. Leave out what the agent already knows.

## long-sentence
Keep every sentence at 25 words or fewer. The check counts words outside code. A code span
counts as one word, and fenced blocks do not count. Split a long sentence at its "and" or "because".

## banned-word
Do not write these words or phrases outside code: `ensure`, `leverage`, `robust`, `seamless`,
`comprehensive`, `simply`, `just`, `utilize`, `various`, `note that`, `in order to`. The check
also catches their inflections, such as `ensures` or `utilized`. Say the concrete thing instead.

## glossary
Use one term per concept. The "not" column lists words that blur the term. The check flags the
words in that column that it can match without guessing.

| term | meaning | not |
|---|---|---|
| bead | one unit of work in the tracker, with a runnable acceptance command | `ticket`, `work item`, `work package`, `task` |
| claim | marking a bead as yours on this branch, which opens its evidence | `lock`, `take`, `grab` |
| record | the evidence folder `loom/evidence/<id>/`, nothing else | `decision record`, `lesson record`, `repro record` |
| evidence | the files close and the verifier read: before, after, neighbour, criteria | `proof`, `artifact` |
| close | rerunning acceptance on the head to be reviewed and writing the after state | `finish`, `complete`, `resolve` |
| verdict | the verifier's PASS, CONCERNS or BLOCKING, stored verbatim | `grade`, `score`, `review result` |
| seal | moving `after.sha` to the commit that holds what close saw | `finalize`, `stamp` |
| park | stopping work on a bead with a reason, keeping its record | `shelve`, `pause`, `abandon` |
| station | one skill, command or agent | `step`, `phase`, `stage` |
| weight class | trivial, normal or one-way door: how much process a request gets | `tier`, `size`, `level` |
| door | one-way (hard to undo) or two-way (cheap to undo) | `reversibility`, `decision type` |
| REQ | one requirement in `loom/requirements/`, with an acceptance command | `story`, `spec item` |
| D-entry | one decision in `loom/decisions/D-NNN.md` | `ADR`, `decision record`, `record` |
| Q | one open question waiting for a D-entry | `TBD`, `open issue` |
| SC | one success criterion in the BRIEF | `KPI`, `goal` |
| loose end | a link in the trace that has no target | `orphan`, `dangling`, `gap` |
| guard | the hook that blocks edits and commits outside a claim | `gatekeeper`, `blocker` |
| watch | the paths the guard protects | `protected`, `tracked` |
| override | a logged, scoped, expiring exception to the guard | `bypass`, `waiver`, `skip` |
| owner | the person who decides one-way doors and accepts the work | `stakeholder`, `boss`, `client` |

## when-not-to-use
End every file with one line that starts with `When not to use:`. Name the nearest case where
another station fits better, and name that station.

## worked-example
Give every file exactly one section headed `## Example` (or `## Worked example`). Keep it at
10 lines or fewer, not counting blank lines. Show one real input and the output it gives.

## length
A body is every line after the frontmatter. Keep every station body at 500 lines or fewer: Anthropic's
limit for a SKILL.md body. Source: "Skill authoring best practices",
<https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices>, retrieved 2026-12-14.
No official number exists for agents or commands, so the same ceiling applies. Short is not the goal; each line has to earn its tokens.
- Ask of every paragraph: does the agent already know this? Cut what it knows.
- Move record formats, flag lists and examples over 10 lines to `references/`.
- Link every reference file straight from the station, one level deep. A reference linked from
  another reference is often read only in part.
- Give a reference file over 100 lines a contents list at the top.

## form
Pick the form from the failure you saw in a baseline run.
Adapted from superpowers writing-skills v7.0.2 (MIT, © 2025 Jesse Vincent); see THIRD_PARTY_NOTICES.md

| The agent... | Write | Not |
|---|---|---|
| skips a rule under pressure | the rule, its reason, a rationalization table | soft advice |
| produces the wrong shape | the shape itself: parts, in order | a list of things not to do |
| leaves out a required part | a required slot in the template | a reminder near the template |
| has a step that applies only in some cases | a condition on something it can see | a rule with exceptions |

Match freedom to risk: prose for judgement calls, an exact command in a fenced block for a step
that breaks when done differently.

## code-fence
Put every command, file layout and template the agent copies in a fenced block. Fenced text is
not prose: it does not count for long-sentence. Use one real, runnable example from the running
example story, not one per language and not a fill-in template. Templates live in `assets/templates/`.

## agents
Give an agent one job. Its description says when to hand work to it. Grant only the tools that job
needs; a reviewing agent gets read-only tools. End its body with the exact shape of its report.

## Modal verbs
Explain the reason instead of a heavy-handed `MUST` (skill-creator SKILL.md:139, :302).
- Required step: a plain imperative, with no modal. Write "Run `L status`", not "You `should` run it".
- Hard limit loom enforces: a fact with its reason. Write "claim refuses a passing test, because it proves nothing".
- Default: `Do X unless Y`. Example: "Report the count unless the owner asked for the ids."
- Option: `You may` do it. Example: "You may also list the titles."
- Not in a body: `should`, `must`, `ought`, `need to`. Rule `modal-verb`.
- Not anywhere: `MUST`, `NEVER` or `ALWAYS` in capitals. Rule `all-caps`.
- The word `never` appears only with `because` in the same sentence. Rule `never-without-because`.
- A description reads "<what it does>. `Use when` <triggers>." Rule `description-shape`.

Run `python3 scripts/style_check.py --modal PATH` to check these four rules alone.

## Scope of the check
The prose rules read the body. The banned words and the glossary also read the frontmatter
`description:`, since the agent reads it to pick a station. Text in code spans and fenced blocks
is exempt from every prose rule.

## running-example
Every `## Example` in a skill, command or agent tells one story, so the stations read as one journey:
- `tally` is a small Python command-line tool like `wc`: `tally notes.txt` prints lines, words and bytes.
- The owner says `Scripts need to read tally's output. Add JSON.` The story has SC-1 and SC-2.
- Q-01 and Q-02 become D-001 and D-002, then REQ-OUT-01 to 03 and beads `tally-1` to `tally-3`.
- A bug: `printf 'a\nb' | tally` prints `lines 1`, because the last line has no newline. Bead `tally-4` fixes it.
- `tally-6` fixed it again for `\r\n` endings; PM-001 found the acceptance tried one input class.
- Harvest proposes one lesson from PM-001: give every acceptance command one unusual input.

Take every example from this story instead of inventing a second project. Real project names, real domains and loom's own D-entry ids stay out of shipped text.

## generic
`python3 scripts/style_check.py --generic` fails on three things. Fix each hit by rewriting the text. Never edit this list to let a file pass, because the list is the owner's.
- `generic-term`: a word from the list below, or from `.generic-terms.local` at the repo root.
  The shipped list holds only neutral patterns; `acme` stands for any real name.
  Put your own project names and domain words in `.generic-terms.local`, one regular expression per line.
  The file is git-ignored, so the names stay out of every release.
- `internal-id`: a citation of loom's own decisions or friction log, such as `(D-015)` or `per D-024`. Write the reason in words.
- `example-story`: a skill, command or agent whose `## Example` does not use the tally story.

```generic-terms
(?i)\bacme\b
\bloom-(?!off\b|local\b|art\b|hero\b|css\b|work\b)[a-z0-9]{3}\b
/Users/
/home/[a-z][a-z0-9_-]*/
```

## Example
A sentence that breaks three rules, then the fix:
```
Simply leverage the decision record in order to ensure the ticket is finalized.
```
`style_check` names `banned-word` four times and `glossary` three times. The fix:
```
Read the D-entry, then seal the bead.
```

When not to use: for what a station is for, read `references/roles.md` instead.
