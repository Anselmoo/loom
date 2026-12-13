"""The design sources live in the plugin: make_art.py rebuilds the sprite."""

from __future__ import annotations

import importlib.util
import re

from conftest import SCRIPT

ROOT = SCRIPT.parent.parent


def _make_art():
    spec = importlib.util.spec_from_file_location("make_art", ROOT / "scripts" / "make_art.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _without_provenance(svg: str) -> str:
    """The shipped file carries a C2PA provenance stamp that make_art.py does not write."""
    svg = re.sub(r' xmlns:c2pa="[^"]*"', "", svg)
    return re.sub(r"<metadata.*?</metadata>", "", svg, flags=re.S)


def test_art_sprite_rebuilds_the_shipped_file_with_nine_symbols() -> None:
    sprite = _make_art().sprite()
    shipped = (ROOT / "assets" / "loom-art.svg").read_text(encoding="utf-8")
    assert sprite == _without_provenance(shipped)
    assert len(re.findall(r'<symbol id="loom-[a-z-]+"', sprite)) == 9


def test_art_sprite_uses_only_loom_css_tokens() -> None:
    css = (ROOT / "assets" / "loom.css").read_text(encoding="utf-8")
    defined = set(re.findall(r"(--[a-z0-9-]+):", css))
    used = set(re.findall(r"var\((--[a-z0-9-]+),", _make_art().sprite()))
    assert used and used <= defined, used - defined


def test_art_sprite_sources_moved_into_the_plugin() -> None:
    assert (ROOT / "references" / "DESIGN.md").is_file()
    assert (ROOT / "references" / "PHILOSOPHY.md").is_file()
    assert not (ROOT / "docs" / "design").exists()
