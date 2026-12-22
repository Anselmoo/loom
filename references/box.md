# Blind boxes

A blind box holds an answer nobody on the blind run may see. Pack it before the work, fix the
result in Git, then open the box and compare. `L` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/loom.py"`.

## What a box shows

| question | answer |
|---|---|
| Did the box, its question or its rule change after packing? | shown: `L box check` compares hashes and fields with the first commit of the box |
| Was the result fixed before the logged opening? | shown: the result commit comes before the commit that logs the opening |
| Was a logged opening removed later? | shown, as long as the history of the branch is kept |
| Did somebody open a copy without logging it? | not shown: decrypting leaves no trace in the file, so this rests on the holder |
| Did the analyst know the answer from elsewhere? | not shown |

Report a passed check as "unchanged, and result before logged opening". Do not report it as "nobody looked".
A person who can rewrite the history can also rewrite the order. Push each step, so that the remote holds a copy.

## Before the first box
- Install `age` (<https://age-encryption.org>). Loom calls it on this machine and sends nothing anywhere.
- Pick a holder, best a person who does not do the blind run. If the analyst holds the key, read the next section first. The holder runs `age-keygen` and keeps the private key in a password manager.
- The holder gives you the public key, which starts with `age1`. A private key stays out of the chat and the repo, because either copy can open the box.

## When the analyst holds the key
The box still shows that nothing changed after packing and that the result came before the logged opening.
It does not show that the analyst was blind: they could open a copy at any time, and no check would see it.
- Name it in the record: `--holder "<who>, also the analyst"`. The text is fixed at packing, so a reader sees it later.
- Let another person or a separate session choose and pack the answer, because an analyst who packed it knows it.
- Write the rule so that it leaves no choice after the opening: a number, a tolerance and what counts as a miss.
- Keep the key in a password manager and pipe it in with `--identity -`, so that opening is a deliberate step.
- Report "self-held key, result fixed before the logged opening". Do not report it as an independent blind test.

## Steps
1. Keep the readable answer outside the repo; pack refuses one inside it.
2. Pack: `L box pack <id> --answer <file> --question "<question>" --rule "<when a result passes>" --holder <who> --recipient age1...` -> verify: `L box check` prints `intact, closed`
3. Commit and push `<root>/boxes/`. Ask the owner to move or delete the readable answer, because loom leaves it in place.
4. Do the blind run. Commit the result as one file and push it.
5. The holder opens the box: `L box open <id> --result <file> --identity <key file> --by <who> --why "<reason>" --out <new file>`.
   With `--identity -` the key comes from a pipe, so a password manager can supply it without a file.
6. Commit `<root>/boxes/<id>.toml` in a commit of its own -> verify: `L box check` prints `opened 1 time, after the result`
7. Compare the result with the answer by the stored rule. Put a correction in a new file; changing the logged result fails the check.

## In CI
```bash
python3 <loom checkout>/scripts/loom.py box check
```
- Fetch the full history (`fetch-depth: 0` on GitHub, `GIT_DEPTH: 0` on GitLab). The check refuses a shallow clone that holds boxes.
- Merge the branch with a merge commit. A squash or rebase replaces the commits that show the order, and the check then fails.

## Files
`<root>/boxes/<id>.age` is the encrypted answer. `<root>/boxes/<id>.toml` is written by `loom.py box` only:
```toml
schema = 1
box = "tally-count"
question = "How many lines has notes.txt?"
rule = "the count is equal"
holder = "<who>"
recipient = "age1..."
box_sha256 = "<hash of the .age file>"
payload_sha256 = "<hash of the answer with a random nonce, so nobody can guess it by hashing>"
packed_at = "<ISO time>"

[[opened]]
at = "<ISO time>"
by = "<who>"
why = "scoring"
result = "results/count.txt"
result_sha = "<commit that fixed the result>"
result_blob = "<Git blob of the result>"
```

## Example
The owner knows how many lines `notes.txt` has and wants to know whether tally agrees.
```
L box pack tally-count --answer ~/answer.txt --question "How many lines has notes.txt?" \
  --rule "the count is equal" --holder "<holder>" --recipient age1...
# commit and push the box, run tally, commit and push results/count.txt
L box open tally-count --result results/count.txt --identity - --by "<holder>" --why scoring --out ~/opened.txt
L box check
loom box check: tally-count intact, opened 1 time, after the result
```

When not to use: for a claim a test can settle in the open; use the research skill instead.
