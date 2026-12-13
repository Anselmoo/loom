"""command output with a DEL byte keeps record.toml readable.

TOML 1.0 basic strings forbid U+0000..U+0008, U+000A..U+001F and U+007F unescaped. JSON
escapes all of them except U+007F, so `toml_value` must escape DEL itself.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from conftest import git, loom

from loomlib.common import toml_value

EVIDENCE = Path("loom") / "evidence" / "tl-b1n.1"
DEL_RUN = "printf 'x\\177y\\n'; test -f src/feature.txt"


def test_del_byte_in_output_keeps_the_record_readable(repo: Path) -> None:
    """open and close on an output with DEL exit 0, and the record parses and keeps DEL."""
    assert loom.main(["open", "tl-b1n.1", "--run", DEL_RUN]) == 0
    before = tomllib.loads((repo / EVIDENCE / "record.toml").read_text())
    assert "x\x7fy" in before["before"]["output"] and "[exit 1]" in before["before"]["output"]
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    rec = tomllib.loads((repo / EVIDENCE / "record.toml").read_text())
    assert "x\x7fy" in rec["after"]["output"] and "[exit 0]" in rec["after"]["output"]
    assert "\x7f" not in (repo / EVIDENCE / "record.toml").read_text()


def test_toml_value_round_trips_every_code_point() -> None:
    """Every non-surrogate code point survives toml_value -> tomllib, alone and in a string."""
    chars = [chr(c) for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF]
    for ch in chars:
        got = tomllib.loads(f"v = {toml_value(ch)}")["v"]
        assert got.encode("utf-8") == ch.encode("utf-8"), hex(ord(ch))
    joined = "".join(chars)
    assert tomllib.loads(f"v = {toml_value(joined)}")["v"].encode("utf-8") == joined.encode("utf-8")


def test_toml_value_escapes_del_as_u007f() -> None:
    """DEL is written as the TOML escape \\u007F; plain text stays as before.

    Compared as bytes so a failure prints escaped reprs, never a raw DEL that would land in
    the claim's own record.toml.
    """
    assert toml_value("a\x7fb").encode("utf-8") == b'"a\\u007Fb"'
    assert toml_value("ä\t\"\\").encode("utf-8") == '"ä\\t\\"\\\\"'.encode("utf-8")
