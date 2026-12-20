# Shared coordination repository (experimental)

A product repository can opt into one separately versioned source of decisions,
requirements, briefs and reusable lessons. Code, bead exports, execution evidence,
post-mortems and local claims stay with the product. Existing installations need
no changes.

## Source layout and configuration

Use a private Git repository where appropriate. One directory per product:

```text
projects/
  tally/
    BRIEF.md
    decisions/
      D-001.md
    requirements/
      io.md
    lessons/
      L-001.md
```

Use UTF-8 Markdown and flat document directories; do not put credentials or
other secrets in the source documents or remote URL. Set the following in the
product repo's existing loom configuration:

```toml
[tool.loom.coordination]
repository = "https://example.invalid/tally-coordination.git"
project = "tally"
```

The URL must match the coordination checkout's Git origin exactly. The project
identifier selects a namespace, so different products can use the same repository.
Each machine or VM checks out the coordination repository independently. Fetch
and review the source with Git; loom does not fetch, push or manage credentials.
Without the stanza, loom ignores `loom/coordination.json`, and
`coordination status` reports it as `ignored_manifest`. A plain commit of a
manifest without its stanza is still refused.

## Migrate and sync

First copy the existing product brief, decisions and requirements into the source
and commit them. Reconcile competing edits before enabling coordination. An
initial sync refuses to overwrite differing local documents or remove local
documents absent from the source. Then, from the product repository, using
the loom CLI from your installation:

```sh
python3 /path/to/loom/scripts/loom.py coordination sync \
  --checkout ../tally-coordination \
  --revision "$(git -C ../tally-coordination rev-parse HEAD)"
python3 /path/to/loom/scripts/loom.py coordination verify --checkout ../tally-coordination
python3 /path/to/loom/scripts/loom.py coordination status
```

Commit the materialized Markdown and `loom/coordination.json` together with the
product configuration, preferably separately from implementation work. Stage the
documents, the manifest and the configuration, then run a plain `git commit`.
The commit hook checks that the index holds a complete snapshot. It refuses
`git commit -a`, a commit with paths, or staging and committing in one command
while the snapshot or its configuration has uncommitted changes, because the
hook cannot see what such a commit would record. Every worker
can now verify the same pinned state without a source checkout:

```sh
python3 /path/to/loom/scripts/loom.py coordination verify
```

The manifest binds the source URL, project, exact commit and file hashes.
A source checkout is read from committed Git blobs, never the working tree.
The copy preserves existing loom trace and acceptance workflows. Direct edits to
managed documents through the file hooks are refused in block mode; edit the
source repository with normal Git review instead. For a content-bound confirmation,
run `loom.py --root projects/tally decision-question D-001`, show it to the owner, then
`loom.py --root projects/tally decision-confirm D-001 --by <owner>` from the
source checkout with its owner configured; commit the result there. Update the product snapshot only
when no local claim exists. Claim and evidence records store the same pin; changing
it invalidates the continuation of an existing record. Keep its original product
snapshot available in Git, and open new work against a new pin. `loom open`,
`close` and `amend` check the pin before and after the acceptance command. A
snapshot that has already drifted is refused before the command runs. An edit
the command itself makes is refused only afterwards and stays on disk; restore
the snapshot from Git before opening again. An edit the command makes and then
reverts is not detected. The local check
detects accidental drift; `verify --checkout` additionally checks the source commit.
If sync is interrupted, run the same sync again: it finishes when each document
still matches the old manifest or the new source. Otherwise restore the prior
snapshot from Git, delete managed documents that Git does not track, and retry.
Do not repair hashes by hand.

## Task coordination and limits

With Beads configured, independently provision the same supported shared Beads
backend for each VM. Loom uses its existing tracker integration, not the Git
repository, for task state. Keep exports and evidence in product Git. With the file
tracker, task state is not a distributed lock.

This is a document-coordination proof of concept, not a distributed transaction
protocol. The local claim guard still does not renew or fence a remote Beads lease.
Do not run competing distributed writers on a bead until heartbeat, ownership
checks and stale-worker fencing have been implemented and exercised against a
real shared backend. Git review and separate product branches are needed even
when workers use the same snapshot. Hooks are not a security sandbox, and the
manifest is not a signature or a substitute for trusted source verification.
Snapshot updates use atomic per-file replacement, not a multi-file transaction;
run one sync process per worktree. CI should verify against the trusted source
commit when that checkout is available. Lessons are curated Markdown, not
automatically generated or silently promoted into agent instructions.
