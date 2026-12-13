"""POC — not production code, may be deleted.

loomlib: the modules behind scripts/loom.py, split by concern.

    common     git and shell helpers, TOML writer, LoomError
    config     where <root> is and what the hooks enforce (Settings)
    beads      bd adapter with a beads.jsonl fallback
    evidence   open / close / amend / seal / park / verdict / check
    claims     which bead this branch works on (<root>/.state/claims/)
    overrides  logged, scoped, expiring overrides (<root>/overrides.toml)
    guard      the hook entry points
    trace      the Brief -> REQ -> D -> bead -> evidence -> PM graph and its loose ends
    report     fills assets/report-template.html
    pm         post-mortems
    status     one screen of state and the next command
    cli        argparse wiring
"""
