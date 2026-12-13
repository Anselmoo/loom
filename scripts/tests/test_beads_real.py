"""POC — not production code, may be deleted.

The bd adapter against a real `bd` (skipped when bd is not installed): the tests elsewhere
strip bd from PATH and read the committed export, so the argument order of the bd calls is
only proven here.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import git

BD = shutil.which("bd", path=os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin")
pytestmark = pytest.mark.skipif(BD is None, reason="bd is not installed")


def test_read_bead_all_beads_and_acceptance_with_real_bd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loomlib.beads import acceptance_command, all_beads, read_bead

    assert BD is not None

    monkeypatch.setenv("PATH", str(Path(BD).parent) + ":/usr/bin:/bin")
    monkeypatch.chdir(tmp_path)
    git(tmp_path, "init", "-q", "-b", "main")
    subprocess.run([BD, "init", "-q", "--prefix", "lt"], cwd=tmp_path, check=True, capture_output=True, timeout=120)
    out = subprocess.run(
        [
            BD,
            "create",
            "Read a header",
            "-t",
            "feature",
            "--spec-id",
            "REQ-IO-01",
            "--acceptance",
            "header read (`test -f src/x.txt`)",
            "--silent",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    bead_id = out.stdout.strip().split()[-1]
    bead = read_bead(tmp_path, bead_id, tmp_path / "loom")
    assert bead["id"] == bead_id and bead["spec_id"] == "REQ-IO-01"
    assert acceptance_command(bead) == "test -f src/x.txt"
    assert bead_id in {b["id"] for b in all_beads(tmp_path, tmp_path / "loom")}
