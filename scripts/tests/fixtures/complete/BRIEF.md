# BRIEF — fixture

## Problem
- problem: CSV files with a header row are read as data
- target user: analyst
- non-goals: Excel files

## Success criteria (falsifiable)
- SC-1: a CSV with a header reads into named columns — tested by: `test -f src/feature.txt`

## Open questions
- Q-01: Is the first row always a header? — default: yes, unless --no-header
