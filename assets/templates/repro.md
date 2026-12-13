# Repro: <defect in one line>

- steps: <numbered steps a user takes>
- expected: <what should happen>
- actual: <what happens, with the output quoted>
- environment: <OS, language version, package version, commit sha>
- smallest failing command: `<one command that exits non-zero today>`

Example:
- steps: 1. run `printf 'a\nb' | tally` (two lines, no newline at the end)
- expected: `lines 2`
- actual: `lines 1`
- environment: Linux, Python 3.12, tally at 1a2b3c4
- smallest failing command: `printf 'a\nb' | tally | grep -q '^lines 2'` (exit 1)

## Hypotheses
| hypothesis | predicted signature | command | result | verdict |
|---|---|---|---|---|
| <mechanism> | <what the data shows if it holds> | `<check>` | <output> | <holds / refuted> |
| e.g. lines counts newline characters | a final newline adds one line | `printf 'a\nb\n' \| tally` | `lines 2` | holds |
