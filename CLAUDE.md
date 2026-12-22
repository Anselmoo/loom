# loom: notes for agents working on this repo

The repo root is the plugin. Skills, commands and agents are the product; `scripts/` holds the `loom.py` CLI they call.

- Run the tests: `uv run --no-project --with pytest python -m pytest -q scripts/tests`
- Check the text: `python3 scripts/style_check.py`, `--generic`, `--stations`, `--self-test`
- Every shipped example uses the tally story in `references/style.md`; no real project names.
- Mutation testing runs in CI (`tox -e mutation-shard`, `tox -e mutation-score`), not locally.
