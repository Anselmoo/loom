#!/usr/bin/env python3
"""Check loom's user-facing text against references/style.md and references/roles.md.

This is the only new file in scripts/ for loom 0.4.0 (owner rule); it reads files and
never writes. Modes:

    python3 scripts/style_check.py [PATH ...]   # prose rules (default: the station files)
    python3 scripts/style_check.py --length [PATH ...]   # body length budgets
    python3 scripts/style_check.py --generic [PATH ...]  # no real projects, run ids or internal citations
    python3 scripts/style_check.py --roles      # every skill, command and agent has a role card
    python3 scripts/style_check.py --stations [PATH ...]   # the four station techniques
    python3 scripts/style_check.py --self-test  # every rule against the samples in evals/style/

Each problem is one line: `<path>:<line>: <rule>: <detail>`.
Exit 0 when every check passes, 1 when one fails, 2 on bad usage.
"""

from __future__ import annotations

import argparse
import bisect
import io
import re
import sys
import tokenize
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROLES = Path("references") / "roles.md"
GUIDE = REPO / "references" / "style.md"
SAMPLES = REPO / "evals" / "style"

# --- role cards ----------------------------------------------------------------------------
CARD_FIELDS = ("job", "decides alone", "asks the owner", "refuses", "hands off", "serves")
PRINCIPLES = ("Purpose", "Proportion", "Anti-drift", "Enough", "Toolkit")
# Stations that end with something for the owner render a page and print its path last.
OWNER_FACING = {
    "command: loom",
    "command: loom-decide",
    "command: loom-status",
    "command: loom-close",
    "command: loom-trace",
    "command: loom-view",
    "skill: work-packages",
}

# --- prose rules (references/style.md is the source; --self-test checks they agree) ----------
SENTENCE_CAP = 25
BANNED = {
    "ensure": r"ensur(?:e|es|ed|ing)",
    "leverage": r"leverag(?:e|es|ed|ing)",
    "robust": r"robust(?:ly|ness)?",
    "seamless": r"seamless(?:ly)?",
    "comprehensive": r"comprehensive(?:ly)?",
    "simply": r"simply",
    "just": r"just",
    "utilize": r"utili[sz](?:e|es|ed|ing|ation)",
    "various": r"various",
    "note that": r"note\s+that",
    "in order to": r"in\s+order\s+to",
}
# Words the glossary says not to use, as (pattern, the glossary term to use instead).
GLOSSARY = [
    (r"tickets?", "bead"),
    (r"work\s+items?", "bead"),
    (r"work\s+packages?", "bead"),
    (r"decision\s+records?", "D-entry"),
    (r"ADRs?", "D-entry"),
    (r"proofs?", "evidence"),
    (r"finali[sz](?:e|es|ed|ing)", "seal"),
    (r"shelv(?:e|es|ed|ing)", "park"),
    (r"tiers?", "weight class"),
    (r"orphans?|orphaned|dangling", "loose end"),
    (r"bypass(?:es|ed|ing)?|waivers?", "override"),
    (r"stakeholders?", "owner"),
    # "record" is the evidence folder only: flag it as a noun for a D-entry, REQ, lesson or repro.
    (r"(?:D-entry|D-entries|REQ|lesson|repro)\s+records?", "record (the evidence folder only)"),
    (
        r"records?\s+(?:of|for)\s+(?:a|an|the|each|every)?\s*(?:decision|D-entry|REQ|lesson)s?",
        "record (the evidence folder only)",
    ),
]
WHEN_NOT = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?when not to use(?:\*\*)?:", re.I)
EXAMPLE_HEADING = re.compile(r"^#{2,6}\s+(?:worked\s+)?example\b", re.I)
EXAMPLE_CAP = 10
BUDGETS = {"skill": 500, "agent": 500, "command": 500}  # Anthropic: SKILL.md body under 500 lines

REQUIRED_RULES = (
    "banned-word",
    "long-sentence",
    "when-not-to-use",
    "worked-example",
    "glossary",
    "length",
    "roles",
    "modal-verb",
    "all-caps",
    "never-without-because",
    "description-shape",
    "generic-term",
    "internal-id",
    "example-story",
)
GENERIC_RULES = ("generic-term", "internal-id", "example-story")


class UsageError(Exception):
    pass


def shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO))
    except ValueError:
        return str(path)


def problem(path: Path | str, line: int, rule: str, detail: str) -> str:
    return f"{path if isinstance(path, str) else shown(path)}:{line}: {rule}: {detail}"


# --- parsing --------------------------------------------------------------------------------
def body_start(lines: list[str]) -> int:
    """Index of the first body line: after a leading `---` frontmatter block, else 0."""
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return i + 1
    return 0


def description_units(lines: list[str], start: int) -> list[list[tuple[int, str]]]:
    """The frontmatter `description:` value (with indented continuation lines) as one unit."""
    unit: list[tuple[int, str]] = []
    for i in range(1, max(start - 1, 1)):
        line = lines[i]
        if line.startswith("description:"):
            unit = [(i + 1, line[len("description:") :])]
        elif unit and line[:1] in (" ", "\t"):
            unit.append((i + 1, line))
        elif unit:
            break
    return [unit] if unit else []


def mask(text: str) -> str:
    """Hide code spans (one word each) and link targets; keep every offset."""
    text = re.sub(r"`+[^`]*`+", lambda m: "C" + "_" * (len(m.group()) - 1), text)
    return re.sub(r"\]\([^)]*\)", lambda m: "]" + " " * (len(m.group()) - 1), text)


def body_units(lines: list[str], start: int) -> list[list[tuple[int, str]]]:
    """Prose units of the body: paragraphs joined across hard wraps, list items, headings and
    table cells. Fenced blocks are skipped. Each unit is [(line number, text), ...]."""
    units: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    fence = ""

    def flush() -> None:
        nonlocal current
        if current:
            units.append(current)
        current = []

    for i in range(start, len(lines)):
        line, n = lines[i], i + 1
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            continue
        if m := re.match(r"(```+|~~~+)", stripped):
            flush()
            fence = m.group(1)
            continue
        if not stripped:
            flush()
        elif stripped.startswith("#"):
            flush()
            units.append([(n, stripped.lstrip("#"))])
        elif stripped.startswith("|"):
            flush()
            if not re.fullmatch(r"[|:\-\s]+", stripped):
                units += [[(n, cell)] for cell in stripped.strip("|").split("|") if cell.strip()]
        elif re.match(r"([-*+]|\d+[.)])\s", stripped):
            flush()
            current = [(n, re.sub(r"^([-*+]|\d+[.)])\s+", "", stripped))]
        else:
            current.append((n, stripped))
    flush()
    return units


def joined(unit: list[tuple[int, str]]) -> tuple[str, list[int], list[int]]:
    """Join a unit's lines with spaces; return the masked text, line starts and line numbers."""
    starts, numbers, parts, pos = [], [], [], 0
    for n, text in unit:
        starts.append(pos)
        numbers.append(n)
        parts.append(text)
        pos += len(text) + 1
    return mask(" ".join(parts)), starts, numbers


def line_at(starts: list[int], numbers: list[int], offset: int) -> int:
    return numbers[bisect.bisect_right(starts, offset) - 1]


# --- prose rules ----------------------------------------------------------------------------
def word_rules(path: Path, units: list[list[tuple[int, str]]]) -> list[str]:
    out = []
    for unit in units:
        text, starts, numbers = joined(unit)
        for word, pattern in BANNED.items():
            for m in re.finditer(rf"\b{pattern}\b", text, re.I):
                out.append(
                    problem(path, line_at(starts, numbers, m.start()), "banned-word", f"'{m.group()}' (banned: {word})")
                )
        for pattern, term in GLOSSARY:
            for m in re.finditer(rf"\b(?:{pattern})\b", text, re.I):
                out.append(
                    problem(path, line_at(starts, numbers, m.start()), "glossary", f"'{m.group()}': use '{term}'")
                )
    return out


def sentence_rule(path: Path, units: list[list[tuple[int, str]]]) -> list[str]:
    out = []
    for unit in units:
        text, starts, numbers = joined(unit)
        pos = 0
        for m in re.finditer(r"[.!?](?=\s|$)|$", text):
            sentence = text[pos : m.end()]
            words = re.findall(r"[A-Za-z0-9][\w'’-]*", sentence)
            if len(words) > SENTENCE_CAP:
                first = pos + len(sentence) - len(sentence.lstrip())
                out.append(
                    problem(
                        path,
                        line_at(starts, numbers, first),
                        "long-sentence",
                        f"{len(words)} words (cap {SENTENCE_CAP})",
                    )
                )
            pos = m.end()
            if pos >= len(text):
                break
    return out


# --- modal verbs ------------------------------------------------------------------------------
MODALS = re.compile(r"\b(should|must|ought|needs? to)\b", re.I)
SHOUTING = re.compile(r"\b(MUST|NEVER|ALWAYS)\b")
NEVER = re.compile(r"\bnever\b", re.I)
BECAUSE = re.compile(r"\bbecause\b", re.I)
DESCRIPTION_SHAPE = re.compile(r"\S.*?[.!?]\s+Use when\s+\S.*[.!?]$", re.S)


def sentences(text: str):
    """Yield (offset, sentence) for each sentence of a masked prose unit."""
    pos = 0
    for m in re.finditer(r"[.!?](?=\s|$)|$", text):
        yield pos, text[pos : m.end()]
        pos = m.end()
        if pos >= len(text):
            break


def modal_rules(path: Path, lines: list[str], start: int) -> list[str]:
    """Imperative steps (no should/must/ought/need to in the body), no all-caps
    MUST/NEVER/ALWAYS anywhere, "never" only with "because", and the description shape
    "<what it does>. Use when <triggers>."."""
    out = []
    described = description_units(lines, start)
    for unit in body_units(lines, start):
        text, starts, numbers = joined(unit)
        for m in MODALS.finditer(text):
            out.append(
                problem(
                    path,
                    line_at(starts, numbers, m.start()),
                    "modal-verb",
                    f"'{m.group()}': write the step as an imperative or a fact with its reason",
                )
            )
        for pos, sentence in sentences(text):
            if (hit := NEVER.search(sentence)) and not BECAUSE.search(sentence):
                out.append(
                    problem(
                        path,
                        line_at(starts, numbers, pos + hit.start()),
                        "never-without-because",
                        "'never' needs its reason ('because ...') in the same sentence",
                    )
                )
    for unit in described + body_units(lines, start):
        text, starts, numbers = joined(unit)
        for m in SHOUTING.finditer(text):
            out.append(
                problem(
                    path,
                    line_at(starts, numbers, m.start()),
                    "all-caps",
                    f"'{m.group()}': state the rule and its reason instead",
                )
            )
    for unit in described:
        text, starts, numbers = joined(unit)
        value = text.strip().strip("|>").strip().strip("\"'")
        if re.match(r"this (skill|command|agent) should be used", value, re.I) or not DESCRIPTION_SHAPE.match(value):
            out.append(problem(path, numbers[0], "description-shape", "write '<what it does>. Use when <triggers>.'"))
    return out


def structure_rules(path: Path, lines: list[str], start: int) -> list[str]:
    out = []
    fence = ""
    headings: list[tuple[int, bool]] = []  # (index, is example)
    content: list[int] = []  # indices of non-blank lines outside fences
    for i in range(start, len(lines)):
        stripped = lines[i].strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            continue
        if m := re.match(r"(```+|~~~+)", stripped):
            fence = m.group(1)
        elif stripped.startswith("#"):
            headings.append((i, bool(EXAMPLE_HEADING.match(stripped))))
        if stripped:
            content.append(i)
    # when not to use: the last line of the body
    last = content[-1] if content else start
    if not content or not WHEN_NOT.match(lines[last]):
        found = [i for i in content if WHEN_NOT.match(lines[i])]
        detail = (
            "the 'When not to use:' line is not the last line" if found else "no 'When not to use:' line at the end"
        )
        out.append(problem(path, (found[0] if found else last) + 1, "when-not-to-use", detail))
    # worked example: exactly one 'Example' section of at most EXAMPLE_CAP lines
    examples = [k for k, (_, is_example) in enumerate(headings) if is_example]
    if not examples:
        out.append(problem(path, start + 1, "worked-example", "no '## Example' section"))
    for k in examples[1:]:
        out.append(problem(path, headings[k][0] + 1, "worked-example", "a second example section"))
    if examples:
        k = examples[0]
        begin = headings[k][0]
        end = headings[k + 1][0] if k + 1 < len(headings) else len(lines)
        size = sum(1 for i in range(begin + 1, end) if lines[i].strip() and not WHEN_NOT.match(lines[i]))
        if size > EXAMPLE_CAP:
            out.append(problem(path, begin + 1, "worked-example", f"{size} lines (cap {EXAMPLE_CAP})"))
    return out


def kind_of(path: Path) -> str | None:
    if path.name == "SKILL.md":
        return "skill"
    parts = path.resolve().parts
    for kind in ("command", "agent"):
        if f"{kind}s" in parts[:-1]:
            return kind
    return None


def length_rule(path: Path, lines: list[str], start: int) -> list[str]:
    kind = kind_of(path)
    if kind is None:
        return []
    size = len(lines) - start
    cap = BUDGETS[kind]
    if size > cap:
        return [problem(path, start + 1, "length", f"{kind} body is {size} lines (cap {cap})")]
    return []


def check_file(path: Path, prose: bool = True, length: bool = False, modal: bool = False) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    start = body_start(lines)
    out: list[str] = []
    if prose:
        units = body_units(lines, start)
        out += word_rules(path, description_units(lines, start) + units)
        out += sentence_rule(path, units)
        out += structure_rules(path, lines, start)
    if prose or modal:
        out += modal_rules(path, lines, start)
    if length:
        out += length_rule(path, lines, start)
    return sorted(out, key=lambda p: (p.split(":")[0], int(p.split(":")[1])))


# --- station techniques --------------------------------------------------
TABLE_RULE = re.compile(r"\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?")
LIST_ITEM = re.compile(r"(?:[-*+]|\d+[.)])\s+\S")
VERIFY_STEP = re.compile(r"(?:(?:[-*+]|\d+[.)])\s+)?\w.*?\s(?:->|→)\s*verify:\s*`[^`]+`")
RED_FLAGS = re.compile(r"(?:#{1,6}\s+red flags:?|\*\*red flags:?\*\*:?)", re.I)
STATIONS_HELP = (
    "check that each file carries the four station techniques; default: the station files. "
    "1 logic-table: a table whose first header cell is 'condition' or ends in 'shows' and a later one is "
    "'action' or 'do'. 2 verify-step: a line 'step -> verify: `<command>`' (the command in backticks). "
    "3 rationalization-table: a '| excuse | reality |' table, and red-flags: a heading or bold label "
    "'Red flags' whose next non-blank line is a list item. 4 when-read-table: a '| when | read |' table "
    "whose read column names a .md file. Every table needs its separator row and one data row; "
    "lines in fenced blocks do not count."
)
TECHNIQUES = {
    "logic-table": "no '| condition | action |' (or '| <x> shows | do |') table with a data row",
    "verify-step": "no 'step -> verify: `<command>`' line",
    "rationalization-table": "no '| excuse | reality |' table with a data row",
    "red-flags": "no 'Red flags' heading or bold label followed by a list item",
    "when-read-table": "no '| when | read |' table with a row whose read cell names a .md file",
}


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def unfenced(lines: list[str], start: int) -> list[str]:
    """The body lines with fenced blocks blanked out, so offsets stay line numbers."""
    out, fence = [], ""
    for line in lines[start:]:
        stripped = line.strip()
        if fence:
            fence = "" if stripped.startswith(fence) else fence
            out.append("")
        elif m := re.match(r"(```+|~~~+)", stripped):
            fence = m.group(1)
            out.append("")
        else:
            out.append(stripped)
    return out


def tables(body: list[str]) -> list[tuple[list[str], list[list[str]]]]:
    """Every Markdown table as (lower-case header cells, data rows); a header needs a separator row."""
    found = []
    for i in range(len(body) - 1):
        if body[i].startswith("|") and body[i + 1].startswith("|") and TABLE_RULE.fullmatch(body[i + 1]):
            rows = []
            for line in body[i + 2 :]:
                if not line.startswith("|"):
                    break
                rows.append(cells(line))
            found.append(([c.lower() for c in cells(body[i])], rows))
    return found


def has_table(found: list[tuple[list[str], list[list[str]]]], first: str, later: str, cell: str = r".*") -> bool:
    """A table whose first header cell matches `first`, a later header cell matches `later`, and
    one data row whose cell in that later column matches `cell` (searched)."""
    for header, rows in found:
        if not header or not re.fullmatch(first, header[0]):
            continue
        k = next((k for k in range(1, len(header)) if re.fullmatch(later, header[k])), None)
        if k is not None and any(len(row) > k and re.search(cell, row[k]) for row in rows):
            return True
    return False


def red_flags(body: list[str]) -> bool:
    for i, line in enumerate(body):
        if RED_FLAGS.fullmatch(line):
            following = next((b for b in body[i + 1 :] if b), "")
            if LIST_ITEM.match(following):
                return True
    return False


def station_rules(path: Path) -> list[str]:
    """one problem per station technique the file lacks, at its first body line.

    A logic table maps an observable condition to an action, a verify step names the command that
    proves a step, a rationalization table and a red-flags list name the excuses to refuse, and a
    when/read table points at the reference to open. The rules read Markdown structure (header,
    separator and data rows; a label and a list item), so prose that names the words fails."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = body_start(lines)
    body = unfenced(lines, start)
    found = tables(body)
    has = {
        "logic-table": has_table(found, r"condition|.*\bshows", r"action|do"),
        "verify-step": any(VERIFY_STEP.match(line) for line in body),
        "rationalization-table": has_table(found, r"excuses?|rationali[sz]ations?", r"reality"),
        "red-flags": red_flags(body),
        "when-read-table": has_table(found, r"when", r"read", r"\.md\b"),
    }
    return [problem(path, start + 1, rule, detail) for rule, detail in TECHNIQUES.items() if not has[rule]]


# --- which files -----------------------------------------------------------------------------
def station_files(root: Path = REPO) -> list[Path]:
    files = sorted((root / "skills").glob("*/SKILL.md"))
    files += sorted((root / "commands").glob("*.md"))
    files += sorted((root / "agents").glob("*.md"))
    return files


def default_files() -> list[Path]:
    """The station files plus every references/*.md file a station names."""
    files = station_files()
    named = set()
    for f in files:
        named |= set(re.findall(r"references/([\w.-]+\.md)", f.read_text(encoding="utf-8")))
    files += [REPO / "references" / n for n in sorted(named) if (REPO / "references" / n).is_file()]
    return files


def expand(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(p.rglob("*.md"))
        elif p.is_file():
            files.append(p)
        else:
            raise UsageError(f"{p}: no such file or folder")
    return files


# --- role cards ------------------------------------------------------------------------------
def items(root: Path = REPO) -> dict[str, Path]:
    """Every skill, command and agent that exists under root, as {'<kind>: <name>': path}."""
    found = {f"skill: {p.parent.name}": p for p in sorted((root / "skills").glob("*/SKILL.md"))}
    found |= {f"command: {p.stem}": p for p in sorted((root / "commands").glob("*.md"))}
    found |= {f"agent: {p.stem}": p for p in sorted((root / "agents").glob("*.md"))}
    return found


def parse_cards(text: str) -> tuple[dict[str, dict[str, str]], dict[str, tuple[int, str]], dict[str, int]]:
    """Return (cards {item: {field: value}}, removed {item: (line, why)}, card lines {item: line})."""
    cards: dict[str, dict[str, str]] = {}
    removed: dict[str, tuple[int, str]] = {}
    where: dict[str, int] = {}
    section = ""
    current: dict[str, str] | None = None
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            section = line[3:].strip().lower()
            current = None
        elif line.startswith("### "):
            name = line[4:].strip()
            current = cards.setdefault(name, {})
            where.setdefault(name, n)
        elif section.startswith("removed") and (m := re.match(r"- (\w+: [\w-]+) — (.+)", line)):
            removed[m.group(1)] = (n, m.group(2))
        elif current is not None and (m := re.match(r"- ([a-z ]+): (.+)", line)):
            current[m.group(1)] = m.group(2).strip()
    return cards, removed, where


def check_roles_at(root: Path) -> tuple[list[str], list[str]]:
    """Return (problems, cards for items that do not exist under root)."""
    path = root / ROLES
    if not path.exists():
        return [problem(path, 1, "roles", "missing")], []
    cards, removed, where = parse_cards(path.read_text(encoding="utf-8"))
    present = items(root)
    errors = []
    for item, file in present.items():
        if item not in removed and item not in cards:
            errors.append(problem(file, 1, "roles", f"{item}: no role card"))
    # Every card is checked, also one written ahead of its item (finding 3 of loom-bef).
    for item, card in cards.items():
        n = where[item]

        def bad(detail: str, n: int = n, item: str = item) -> None:
            errors.append(problem(path, n, "roles", f"{item}: {detail}"))

        for f in CARD_FIELDS:
            if not card.get(f):
                bad(f"card lacks '{f}'")
        if card.get("serves"):
            named = [t.strip().rstrip(".") for t in card["serves"].split(",")]
            if not named or any(t not in PRINCIPLES for t in named):
                bad(f"'serves' must list only principles ({', '.join(PRINCIPLES)}), got '{card['serves']}'")
        if item.startswith("agent: ") and not card.get("pushes back"):
            bad("agent card lacks 'pushes back'")
        if item in OWNER_FACING and not re.search(r"`L [a-z -]+`.*\.html", card.get("page", "")):
            bad("owner-facing card lacks 'page' (the L command and the .html path it prints last)")
    for item, (n, why) in removed.items():
        cited = re.findall(r"D-\d{3}", why)
        if not cited:
            errors.append(problem(path, n, "roles", f"{item}: removal names no D-entry"))
        for d in cited:
            if not (root / "loom" / "decisions" / f"{d}.md").is_file():
                errors.append(problem(path, n, "roles", f"{item}: removal cites {d}, which does not exist"))
    ahead = sorted(item for item in cards if item not in present)
    return errors, ahead


# --- self-test -------------------------------------------------------------------------------
def guide_terms() -> set[str]:
    """Every backticked phrase in references/style.md, lower case."""
    return {t.lower() for t in re.findall(r"`([^`]+)`", GUIDE.read_text(encoding="utf-8"))}


# --- generic text: no real projects, run ids or internal citations ---------------------------
CITATION = re.compile(r"\(D-\d{3}\)|\b(?:per|see|under|after|by) D-\d{3}\b|\bF-?\d{2,3}\b")
GENERIC_DEFAULT_GLOBS = (
    "skills/*/SKILL.md",
    "commands/*.md",
    "agents/*.md",
    "references/*.md",
    "assets/templates/**/*",
    "hooks/hooks.json",
    "README.md",
    "docs/**/*.md",
    "assets/design/**/*",
    "evals/**/*",
    "scripts/loomlib/*.py",
)
LOCAL_TERMS = ".generic-terms.local"
GENERIC_SKIP = ("evals/style",)  # the planted samples that the self-test needs


def generic_terms(guide: Path | None = None) -> list[re.Pattern[str]]:
    """The term list lives in the style guide, in the fenced block tagged generic-terms."""
    text = (guide or GUIDE).read_text(encoding="utf-8")
    m = re.search(r"```generic-terms\n(.*?)```", text, re.S)
    if not m:
        raise UsageError(f"{shown(guide or GUIDE)}: no ```generic-terms block")
    lines = m.group(1).splitlines()
    local = REPO / LOCAL_TERMS
    if guide is None and local.is_file():  # the owner's private names, never committed
        lines += [line for line in local.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return [re.compile(line.strip()) for line in lines if line.strip()]


def example_section(lines: list[str]) -> str | None:
    out, inside = [], False
    for line in lines:
        if re.match(r"^##\s+(Worked\s+)?[Ee]xample\b", line):
            inside = True
            continue
        if inside and (line.startswith("## ") or line.startswith("When not to use:")):
            break
        if inside:
            out.append(line)
    return "\n".join(out) if inside else None


def is_text(path: Path) -> bool:
    """True for a file that decodes as UTF-8 without a NUL byte; images and other binaries are not text."""
    try:
        data = path.read_bytes()
        data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return b"\0" not in data


def prose_lines(path: Path, text: str) -> list[str]:
    """The lines to check. A Python file keeps only its comments, docstrings and string literals."""
    lines = text.splitlines()
    if path.suffix != ".py":
        return lines
    keep = [""] * len(lines)
    prose = {tokenize.COMMENT, tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in prose:
                for i, part in enumerate(tok.string.split("\n")):
                    if tok.start[0] - 1 + i < len(keep):
                        keep[tok.start[0] - 1 + i] += part + " "
    except (tokenize.TokenError, SyntaxError):
        return lines  # unreadable code: check every line rather than none
    return keep


def generic_rules(path: Path, guide: Path | None = None) -> list[str]:
    if not is_text(path):
        return []
    terms = generic_terms(guide)
    found: list[str] = []
    text = path.read_text(encoding="utf-8")
    lines = prose_lines(path, text)
    for n, line in enumerate(lines, 1):
        if path.name == "style.md" and path.parent.name == "references":
            break  # the guide names the terms it bans
        for t in terms:
            m = t.search(line)
            if m:
                found.append(problem(path, n, "generic-term", f"{m.group(0)!r}: use the tally story or a neutral word"))
                break
        m = CITATION.search(line)
        if m:
            found.append(problem(path, n, "internal-id", f"{m.group(0)!r}: give the reason in words"))
    if path.suffix == ".md" and kind_of(path) in ("skill", "command", "agent"):
        ex = example_section(lines)
        if ex is not None and "tally" not in ex:
            found.append(problem(path, 1, "example-story", "the ## Example does not use the tally story"))
    return found


def generic_files(root: Path = REPO) -> list[Path]:
    skipped = [root / g for g in GENERIC_SKIP]
    out: list[Path] = []
    for g in GENERIC_DEFAULT_GLOBS:
        for p in sorted(root.glob(g)):
            if p.is_file() and not any(p.is_relative_to(s) for s in skipped) and is_text(p) and p not in out:
                out.append(p)
    return out


def self_test() -> int:
    failures = 0
    if not SAMPLES.is_dir():
        print(f"FAIL {shown(SAMPLES)}: missing")
        return 1
    # The guide and the checker must name the same banned words.
    if not GUIDE.is_file():
        failures += 1
        print(f"FAIL {shown(GUIDE)}: missing")
    else:
        terms = guide_terms()
        lost = [w for w in BANNED if w not in terms]
        lost += [
            t
            for t in ("should", "must", "ought", "need to", "Use when", "Do X unless Y", "You may")
            if t.lower() not in terms
        ]
        lost += [
            t
            for t in (
                "ticket",
                "work item",
                "work package",
                "decision record",
                "ADR",
                "proof",
                "finalize",
                "shelve",
                "tier",
                "orphan",
                "dangling",
                "bypass",
                "waiver",
                "stakeholder",
            )
            if t.lower() not in terms
        ]
        ok = not lost
        failures += not ok
        print(
            f"{'ok  ' if ok else 'FAIL'} guide: style.md names every checked word" + ("" if ok else f"; missing {lost}")
        )
    covered: set[str] = set()
    for case in sorted(p for p in SAMPLES.iterdir() if p.is_dir()):
        expect = (case / "EXPECT").read_text(encoding="utf-8").strip()
        if (case / ROLES).exists():
            problems, _ = check_roles_at(case)
        elif expect in GENERIC_RULES or (case / "GENERIC").exists():
            problems = [p for f in sorted(case.rglob("*.md")) for p in generic_rules(f)]
        else:
            problems = [p for f in sorted(case.rglob("*.md")) for p in check_file(f, prose=True, length=True)]
        rules = {p.split(": ")[1] for p in problems}
        want = set() if expect == "clean" else {expect}
        covered |= want
        ok = rules == want
        failures += not ok
        print(
            f"{'ok  ' if ok else 'FAIL'} {case.name}: "
            f"expected {sorted(want) or 'clean'}, got {sorted(rules) or 'clean'}"
        )
        if not ok:
            for p in problems:
                print(f"     {p}")
    for rule in REQUIRED_RULES:
        if rule not in covered:
            failures += 1
            print(f"FAIL {rule}: no planted sample")
    print(f"style_check --self-test: {failures} failure(s)")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check loom's user-facing text.")
    parser.add_argument("paths", nargs="*", metavar="PATH", help="files or folders (default: the station files)")
    parser.add_argument("--length", action="store_true", help="check the body length budgets")
    parser.add_argument("--roles", action="store_true", help="check references/roles.md against the repo")
    parser.add_argument("--self-test", action="store_true", help="run every rule on the samples in evals/style/")
    parser.add_argument("--modal", action="store_true", help="check only the modal-verb rules")
    parser.add_argument("--stations", action="store_true", help=STATIONS_HELP)
    parser.add_argument(
        "--generic",
        action="store_true",
        help="no real project terms, run ids or citations of loom's own decisions; "
        "examples use the tally story; by default also docs, assets/design, evals "
        "(not evals/style) and the comments, docstrings and strings of scripts/loomlib",
    )
    args = parser.parse_args(argv)
    modes = (args.length, args.roles, args.self_test, args.modal, args.stations, args.generic)
    if sum(modes) > 1 or (args.paths and (args.roles or args.self_test)):
        parser.print_usage(sys.stderr)
        print(
            "style_check: choose one mode; "
            "only the prose, --length, --modal, --stations and --generic modes take paths",
            file=sys.stderr,
        )
        return 2
    if args.self_test:
        return self_test()
    if args.roles:
        errors, ahead = check_roles_at(REPO)
        for e in errors:
            print(e)
        if ahead:
            print(f"note: card(s) for items not in the repo yet: {', '.join(ahead)}")
        print(f"style_check --roles: {len(items())} items, {len(errors)} problem(s)")
        return 1 if errors else 0
    if args.generic:
        try:
            gfiles = expand(args.paths) if args.paths else generic_files()
            errors = [p for f in gfiles for p in generic_rules(f)]
        except UsageError as e:
            print(f"style_check: {e}", file=sys.stderr)
            return 2
        for e in errors:
            print(e)
        print(f"style_check --generic: {len(gfiles)} file(s), {len(errors)} problem(s)")
        return 1 if errors else 0
    try:
        files = expand(args.paths) if args.paths else station_files() if args.stations else default_files()
    except UsageError as e:
        print(f"style_check: {e}", file=sys.stderr)
        return 2
    if args.stations:
        errors = [p for f in files for p in station_rules(f)]
        for e in errors:
            print(e)
        print(f"style_check --stations: {len(files)} file(s), {len(errors)} problem(s)")
        return 1 if errors else 0
    mode = "--length" if args.length else "--modal" if args.modal else "prose"
    errors = [
        p
        for f in files
        for p in check_file(f, prose=not (args.length or args.modal), length=args.length, modal=args.modal)
    ]
    for e in errors:
        print(e)
    print(f"style_check {mode}: {len(files)} file(s), {len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
