"""Release from a merged pull request that carries a release:patch, release:minor or release:major label.

Raises the version in every file that holds it, writes a CHANGELOG section, commits to main,
tags vX.Y.Z, pushes both and creates the GitHub release. Run by .github/workflows/release.yml;
reads the pull request from the environment (PR_NUMBER, PR_TITLE, PR_BODY, LABELS).
`--dry-run` prints the new version and the notes and changes nothing.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("major", "minor", "patch")  # highest first: two labels release the higher one
VERSION_FILES = {
    ".claude-plugin/plugin.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    ".claude-plugin/marketplace.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    "pyproject.toml": r'^(version\s*=\s*")(\d+\.\d+\.\d+)(")',
    "CITATION.cff": r"^(version:\s*)(\d+\.\d+\.\d+)()",
}


def part_from(labels: list[str]) -> str | None:
    named = {label.removeprefix("release:") for label in labels if label.startswith("release:")}
    return next((p for p in PARTS if p in named), None)


def bump(version: str, part: str) -> str:
    major, minor, patch = (int(n) for n in version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def notes_from(number: str, title: str, body: str) -> str:
    """The bullets under a '## Changelog' heading in the PR body, else the PR title as one bullet."""
    section = re.search(r"^##\s+Changelog\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S | re.I)
    text = section.group(1).strip() if section else ""
    return text or f"- {title} (#{number})"


def set_versions(old: str, new: str) -> None:
    for name, pattern in VERSION_FILES.items():
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        found = re.findall(pattern, text, re.M)
        if not found or any(v != old for _, v, _ in found):
            sys.exit(f"release: {name} does not hold version {old}; fix it by hand first")
        path.write_text(re.sub(pattern, rf"\g<1>{new}\g<3>", text, flags=re.M), encoding="utf-8")


def add_changelog(new: str, notes: str) -> None:
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    if re.search(rf"^## {re.escape(new)}\b", text, re.M):
        sys.exit(f"release: CHANGELOG.md already has a section for {new}")
    entry = f"## {new} ({datetime.date.today().isoformat()})\n\n{notes}\n\n"
    first = re.search(r"^## ", text, re.M)
    at = first.start() if first else len(text)
    path.write_text(text[:at] + entry + text[at:], encoding="utf-8")


def run(*cmd: str) -> None:
    subprocess.run(cmd, cwd=ROOT, check=True)


def main(argv: list[str]) -> int:
    part = part_from(json.loads(os.environ.get("LABELS", "[]")))
    if part is None:
        print("release: no release:* label; nothing to do")
        return 0
    number, title = os.environ["PR_NUMBER"], os.environ["PR_TITLE"]
    old = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    new, tag = bump(old, part), f"v{bump(old, part)}"
    notes = notes_from(number, title, os.environ.get("PR_BODY") or "")
    print(f"release: {old} -> {new} ({part}, #{number})\n{notes}")
    if "--dry-run" in argv:
        return 0
    set_versions(old, new)
    add_changelog(new, notes)
    run("git", "add", *VERSION_FILES, "CHANGELOG.md")
    run("git", "commit", "-m", f"loom {new} (#{number})")
    run("git", "tag", "-a", tag, "-m", f"loom {new}")
    run("git", "push", "--atomic", "origin", "HEAD:main", tag)
    (ROOT / "notes.md").write_text(notes + "\n", encoding="utf-8")
    run("gh", "release", "create", tag, "--title", f"loom {new}", "--notes-file", "notes.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
