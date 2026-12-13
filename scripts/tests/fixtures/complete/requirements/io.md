### REQ-IO-01 — Read the header row
- statement: the first row of a CSV becomes the column names
- source: SC-1, D-001
- acceptance: [1] columns are named (`test -f src/feature.txt`)
- depends-on: —
- release: 0.1

### REQ-IO-02 — Read Excel
- statement: xlsx files are read like CSV
- source: SC-1
- acceptance: [1] an xlsx reads (`test -f src/xlsx.txt`)
- depends-on: REQ-IO-01
- release: deferred
