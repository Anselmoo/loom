# Response: status report

Used by `/loom:loom` and `/loom:loom-status`. One screen; plain words before ids.

## Shape
**Settings**: <the `settings:` line as printed>
**Claimed**: <bead id and title, mode, acceptance command, record state> | nothing
**Chain per area**: one line per area: `<AREA>: <REQ ok / deferred / LOOSE ...>`
**Loose ends**: every `LOOSE` line, unchanged
**Overrides**: <who, why, until when> | none
**Due**: <post-mortems due> | none
Next: <exactly one command>

## Filled example
**Settings**: enforce = block (repo [tool.loom]); watch = src/ (repo [tool.loom]); tracker = auto (default); answers = ask (default)
**Claimed**: tally-2 "Print several files as one JSON list" (bead), acceptance `pytest tests/test_json.py -k many`, record open (before exit 1)
**Chain per area**: OUT: REQ-OUT-01 ok, REQ-OUT-02 ok, REQ-OUT-03 ok
**Loose ends**: none
**Overrides**: none
**Due**: none
Next: build test-first, then /loom:loom-close tally-2
