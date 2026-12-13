"""The generic check reaches docs, design assets, evals and the prose of loomlib code.

Each case builds a small repo in a temp folder and runs `style_check.py --generic` rules on it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "style_check.py"
_spec = importlib.util.spec_from_file_location("style_check_under_test", SCRIPT)
assert _spec is not None and _spec.loader is not None
style_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(style_check)


def write(root: Path, rel: str, text: str | bytes) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")
    return path


def rules(path: Path) -> set[str]:
    return {p.split(": ")[1] for p in style_check.generic_rules(path)}


def scanned(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in style_check.generic_files(root)}


def test_docs_file_with_a_banned_term_fails(tmp_path: Path) -> None:
    doc = write(tmp_path, "docs/guide.md", "# Guide\n\nAsk Acme for the plan.\n")
    assert rules(doc) == {"generic-term"}
    assert "docs/guide.md" in scanned(tmp_path)
    assert style_check.main(["--generic", str(doc)]) == 1


def test_clean_docs_file_passes(tmp_path: Path) -> None:
    doc = write(tmp_path, "docs/guide.md", "# Guide\n\ntally counts lines, words and bytes.\n")
    assert rules(doc) == set()


def test_loomlib_docstring_with_a_project_id_fails(tmp_path: Path) -> None:
    mod = write(tmp_path, "scripts/loomlib/mod.py", 'def f():\n    """Read the Acme bead."""\n    return 1\n')
    assert rules(mod) == {"generic-term"}
    assert "scripts/loomlib/mod.py" in scanned(tmp_path)


def test_loomlib_comment_and_string_literal_are_prose(tmp_path: Path) -> None:
    comment = write(tmp_path, "scripts/loomlib/c.py", "x = 1  # see the acme bead\n")
    literal = write(tmp_path, "scripts/loomlib/s.py", 'MESSAGE = "bead for Acme is open"\n')
    fstring = write(tmp_path, "scripts/loomlib/f.py", 'def f(n):\n    return f"Acme bead has {n} lines"\n')
    assert rules(comment) == {"generic-term"}
    assert rules(literal) == {"generic-term"}
    assert rules(fstring) == {"generic-term"}


def test_loomlib_code_identifier_is_not_prose(tmp_path: Path) -> None:
    mod = write(
        tmp_path,
        "scripts/loomlib/ids.py",
        "acme = 3\n\n\ndef acme_total(acme_1):\n    return acme + acme_1\n",
    )
    assert rules(mod) == set()


def test_loomlib_prose_is_reported_on_its_own_line(tmp_path: Path) -> None:
    body = 'a = 1\nb = 2\n\n\ndef f():\n    """Two lines.\n\n    The Acme bead is open.\n    """\n'
    mod = write(tmp_path, "scripts/loomlib/lines.py", body)
    found = style_check.generic_rules(mod)
    assert [p.split(": ")[0].rsplit(":", 1)[1] for p in found] == ["8"]


def test_eval_samples_in_evals_style_are_skipped(tmp_path: Path) -> None:
    write(tmp_path, "evals/style/generic-term-bad/SKILL.md", "The plan of Acme.\n")
    write(tmp_path, "evals/route/prompt.md", "Latency at full load.\n")
    seen = scanned(tmp_path)
    assert "evals/route/prompt.md" in seen
    assert not any(name.startswith("evals/style/") for name in seen)


def test_design_assets_are_scanned_but_binary_files_are_not(tmp_path: Path) -> None:
    write(tmp_path, "assets/design/notes.md", "Chip loom-abc is amber.\n")
    write(tmp_path, "assets/design/plate.png", b"\x89PNG\r\n\x1a\n\x00\x00acme\xff\xfe")
    seen = scanned(tmp_path)
    assert "assets/design/notes.md" in seen
    assert "assets/design/plate.png" not in seen
    assert style_check.generic_rules(tmp_path / "assets/design/plate.png") == []


@pytest.mark.parametrize("rel", ["docs/a.md", "evals/b/prompt.md", "assets/design/c.html", "scripts/loomlib/d.py"])
def test_every_widened_folder_is_in_the_default_scope(tmp_path: Path, rel: str) -> None:
    write(tmp_path, rel, "# tally\n")
    assert rel in scanned(tmp_path)
