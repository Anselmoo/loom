"""loom-5, REQ-STAT-01, D-008: the Logic table template and `style_check.py --stations`.

`--stations` passes a file only when it carries the four station techniques: a logic table,
a `step -> verify:` line, a rationalization table with a red-flags list, and a `| when | read |`
table. Each test below removes or bends one technique and expects exactly that one named.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
REPO = SCRIPTS.parent
STYLE = SCRIPTS / "style_check.py"
TEMPLATE = REPO / "assets" / "templates" / "decision-table.md"

_spec = importlib.util.spec_from_file_location("style_check_loom5", STYLE)
assert _spec is not None and _spec.loader is not None
style_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(style_check)

LOGIC = """| bead shows | do |
|---|---|
| `L claim` exits 1 | stop and report |
"""
VERIFY = "- close the bead -> verify: `python3 scripts/loom.py close loom-1`\n"
EXCUSE = """| excuse | reality |
|---|---|
| the test is obvious | a test not seen red may test nothing |
"""
FLAGS = """**Red flags**
- an action that says "use judgement"
"""
READ = """| when | read |
|---|---|
| a branch needs prose | `references/style.md` |
"""
PARTS = {"logic": LOGIC, "verify": VERIFY, "excuse": EXCUSE, "flags": FLAGS, "read": READ}
RULE_OF = {
    "logic": "logic-table",
    "verify": "verify-step",
    "excuse": "rationalization-table",
    "flags": "red-flags",
    "read": "when-read-table",
}
ALL_RULES = sorted(set(RULE_OF.values()))


def doc(**override: str) -> str:
    """A station body with every technique; a keyword replaces that part's text."""
    return "# Station\n\n" + "\n".join(override.get(k, v) for k, v in PARTS.items())


def rules(tmp_path: Path, text: str, name: str = "station.md") -> list[str]:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return sorted({p.split(": ")[1] for p in style_check.station_rules(path)})


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(STYLE), *args], capture_output=True, text=True, cwd=REPO)


# --- acceptance ------------------------------------------------------------------------------
def test_template_passes_stations() -> None:
    result = run("--stations", str(TEMPLATE))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "style_check --stations: 1 file(s), 0 problem(s)" in result.stdout


def test_template_has_logic_table_section_and_keeps_the_matrix() -> None:
    """The matrix section stays; its example row follows the tally story (feat/stations-rewrite)."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "\n## Logic table\n" in text
    matrix = (
        "Rows are criteria, columns are options. Write what each option does on each criterion.\n\n"
        "| criterion | A: <option> | B: <option> | C: <option> |\n"
        "|---|---|---|---|\n"
        "| <what matters to a user of the product> | <how A does> | <how B does> | <how C does> |\n"
        "| <cost to undo if wrong> | | | |\n"
        "| e.g. cost to undo if wrong (Q-01: are the JSON key names public?) | A, keys fixed from 1.0: "
        "a rename breaks every script that reads them | B, keys may change: scripts cannot rely on them | - |\n"
        "\n- default: <option>, because <evidence: a test, a measurement, a cited source>\n"
        "- door: <one-way | two-way>  (one-way: published format, public interface, data migration, "
        "someone else's work)\n"
        "- reversal condition: <an observable event that would reopen this question>\n"
    )
    assert matrix in text


def test_template_passes_modal_rules() -> None:
    assert run("--modal", str(TEMPLATE)).returncode == 0


# --- the four techniques ----------------------------------------------------------------------
def test_full_station_is_clean(tmp_path: Path) -> None:
    assert rules(tmp_path, doc()) == []


@pytest.mark.parametrize("part", sorted(PARTS))
def test_removing_one_technique_names_exactly_it(tmp_path: Path, part: str) -> None:
    assert rules(tmp_path, doc(**{part: ""})) == [RULE_OF[part]]


def test_prose_that_names_the_techniques_fails_all(tmp_path: Path) -> None:
    prose = (
        "# Station\n\nThis station has a logic table with condition and action, a step -> verify line,\n"
        "an excuse and reality table, red flags, and a when and read table for references/style.md.\n"
    )
    assert rules(tmp_path, prose) == ALL_RULES


@pytest.mark.parametrize(
    "header",
    ["| condition | action |", "| pace shows | do |", "| bead shows | do |", "| Condition | Action |"],
)
def test_logic_table_headers_accepted(tmp_path: Path, header: str) -> None:
    table = f"{header}\n|---|---|\n| a | b |\n"
    assert rules(tmp_path, doc(logic=table)) == []


@pytest.mark.parametrize(
    "table",
    [
        "| when | read |\n|---|---|\n| a | `references/style.md` |\n",
        "| excuse | reality |\n|---|---|\n| a | b |\n",
        "| criterion | A: x | B: y |\n|---|---|---|\n| a | b | c |\n",
        "| condition | result |\n|---|---|\n| a | b |\n",
        "| step | action |\n|---|---|\n| a | b |\n",
    ],
)
def test_other_tables_are_not_logic_tables(tmp_path: Path, table: str) -> None:
    assert rules(tmp_path, doc(logic=table)) == ["logic-table"]


@pytest.mark.parametrize(
    ("part", "header"),
    [("logic", "| condition | action |"), ("excuse", "| excuse | reality |"), ("read", "| when | read |")],
)
def test_table_needs_one_data_row(tmp_path: Path, part: str, header: str) -> None:
    assert rules(tmp_path, doc(**{part: f"{header}\n|---|---|\n"})) == [RULE_OF[part]]
    row = "| a | `references/style.md` |\n"
    assert rules(tmp_path, doc(**{part: f"{header}\n|---|---|\n{row}"})) == []


def test_table_needs_its_separator_row(tmp_path: Path) -> None:
    assert rules(tmp_path, doc(logic="| condition | action |\n| a | b |\n")) == ["logic-table"]


def test_tables_inside_a_fence_do_not_count(tmp_path: Path) -> None:
    assert rules(tmp_path, doc(logic=f"```\n{LOGIC}```\n")) == ["logic-table"]


@pytest.mark.parametrize(
    "line",
    [
        "- close the bead -> verify: it works\n",
        "- close the bead -> verify:\n",
        "- close the bead, then verify: `L close loom-1`\n",
        "-> verify: `L close loom-1`\n",
        "```\n- close -> verify: `L close loom-1`\n```\n",
    ],
)
def test_verify_line_needs_a_step_and_a_backticked_command(tmp_path: Path, line: str) -> None:
    assert rules(tmp_path, doc(verify=line)) == ["verify-step"]


@pytest.mark.parametrize(
    "line",
    ["1. close -> verify: `L close loom-1`\n", "close the bead → verify: `L close loom-1` exits 0\n"],
)
def test_verify_line_forms_accepted(tmp_path: Path, line: str) -> None:
    assert rules(tmp_path, doc(verify=line)) == []


@pytest.mark.parametrize(
    "flags",
    [
        "## Red flags\n\n- a vague action\n",
        "**Red flags:**\n- a vague action\n",
        "**Red flags**:\n\n* a vague action\n",
        "### Red flags\n1. a vague action\n",
    ],
)
def test_red_flags_forms_accepted(tmp_path: Path, flags: str) -> None:
    assert rules(tmp_path, doc(flags=flags)) == []


@pytest.mark.parametrize(
    "flags",
    [
        "**Red flags**\n",
        "**Red flags**\n\nA vague action is a red flag.\n- late item\n",
        "Red flags:\n- an item\n",
        "Watch the red flags below.\n- an item\n",
    ],
)
def test_red_flags_needs_a_label_and_a_list_item(tmp_path: Path, flags: str) -> None:
    assert rules(tmp_path, doc(flags=flags)) == ["red-flags"]


def test_when_read_table_must_point_at_a_markdown_file(tmp_path: Path) -> None:
    table = "| when | read |\n|---|---|\n| a branch needs prose | the style guide |\n"
    assert rules(tmp_path, doc(read=table)) == ["when-read-table"]


def test_problem_lines_have_the_usual_shape(tmp_path: Path) -> None:
    path = tmp_path / "s.md"
    path.write_text(doc(read=""), encoding="utf-8")
    [line] = style_check.station_rules(path)
    where, rule, detail = line.split(": ", 2)
    assert where.endswith("s.md:1") and rule == "when-read-table" and "| when | read |" in detail


# --- the command line ------------------------------------------------------------------------
def test_two_files_one_bad_exits_1_and_names_only_the_bad(tmp_path: Path) -> None:
    good, bad = tmp_path / "good.md", tmp_path / "bad.md"
    good.write_text(doc(), encoding="utf-8")
    bad.write_text("# Bad\n\nplain prose\n", encoding="utf-8")
    result = run("--stations", str(good), str(bad))
    assert result.returncode == 1
    lines = [ln for ln in result.stdout.splitlines() if not ln.startswith("style_check")]
    assert len(lines) == 5 and all("bad.md:" in ln for ln in lines)
    assert "style_check --stations: 2 file(s), 5 problem(s)" in result.stdout


def test_plain_prose_exits_1(tmp_path: Path) -> None:
    path = tmp_path / "prose.md"
    path.write_text("# Prose\n\nA station that branches in prose.\n", encoding="utf-8")
    assert run("--stations", str(path)).returncode == 1


def test_stations_combined_with_another_mode_is_usage_error() -> None:
    assert run("--stations", "--length", str(TEMPLATE)).returncode == 2


def test_stations_without_paths_checks_the_station_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    good = tmp_path / "good.md"
    good.write_text(doc(), encoding="utf-8")
    monkeypatch.setattr(style_check, "station_files", lambda: [good])
    assert style_check.main(["--stations"]) == 0
    good.write_text("plain prose\n", encoding="utf-8")
    assert style_check.main(["--stations"]) == 1


def test_help_documents_the_rules() -> None:
    out = run("--help").stdout
    assert "--stations" in out
    for word in ("condition", "verify:", "excuse", "Red flags", "when"):
        assert word in out
