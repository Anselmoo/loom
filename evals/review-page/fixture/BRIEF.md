# BRIEF — tally (sample questions for a made-up product)

## Problem
- problem: sample brief for the question page check; tally is a made-up word counter, not loom and not a real project
- target user: the owner answering a question round
- non-goals: none

## Success criteria (falsifiable)
- SC-1: the page records a typed change — tested by: `sh evals/review-page/check.sh`

## Open questions
- Q-01: Which file format does tally read first? — default: plain text, the format every editor writes
- Q-02: Does tally keep its old command name `wc-lite` as an alias? — default: yes, for one release
- Q-03: Where does tally write its reports? — default: a `reports/` folder in the tally repo
