"""Release from a merged pull request that carries a release:patch, release:minor or release:major label.

The `release-on-merge` job of .github/workflows/ci.yml runs on a push to main, after tox passed on the
pushed commit, and calls this script twice:

- `find-pr` looks up the pull request merged as $GITHUB_SHA (`gh api .../commits/<sha>/pulls`) and
  appends number, title, labels, part and body to $GITHUB_OUTPUT. A push without a merged pull
  request, or one without a release:* label, writes an empty `part` and the release stops there.
- no subcommand raises the version in every file that holds it, writes a CHANGELOG section, commits
  to main, tags vX.Y.Z, pushes both and creates the GitHub release. It reads the pull request from
  the environment (PR_NUMBER, PR_TITLE, PR_BODY, LABELS). `--dry-run` prints the new version and
  the notes and changes nothing.

Only the bullet items under the pull request's `## Changelog` heading reach CHANGELOG.md.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("major", "minor", "patch")  # highest first: two labels release the higher one
VERSION_FILES = {
    ".claude-plugin/plugin.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    ".codex-plugin/plugin.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    ".claude-plugin/marketplace.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    "pyproject.toml": r'^(version\s*=\s*")(\d+\.\d+\.\d+)(")',
    "CITATION.cff": r"^(version:\s*)(\d+\.\d+\.\d+)()",
}
DELIMITER_DRAWS = 5
BULLET = re.compile(r"^\s*[-*] ")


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


def changelog_section(body: str) -> str:
    """The text between a '## Changelog' heading (any case) and the next '##' heading, else ''."""
    section = re.search(r"^##\s+Changelog\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S | re.I)
    return section.group(1) if section else ""


def bullets_from(section: str) -> list[str]:
    """The bullet items of a section, each with its indented continuation lines and sub-bullets.

    An item ends at an unindented line that is not a bullet, or at a blank line followed by a line
    that is not a bullet. Blank lines between items are dropped; anything outside an item is ignored.
    """
    kept: list[str] = []
    in_item = blank = False
    for line in section.splitlines():
        line = line.rstrip()
        if not line:
            blank = True
            continue
        if line.startswith(("- ", "* ")):
            in_item = True
        elif not in_item or not line[0].isspace() or (blank and not BULLET.match(line)):
            in_item = False
        blank = False
        if in_item:
            kept.append(line)
    return kept


def notes_from(number: str, title: str, body: str) -> str:
    """The bullets under a '## Changelog' heading in the PR body, else the PR title as one bullet."""
    return "\n".join(bullets_from(changelog_section(body))) or f"- {title} (#{number})"


def pr_from(pulls: list[dict], sha: str) -> dict | None:
    """The pull request in `pulls` that was merged as commit `sha`, else None."""
    return next((pr for pr in pulls if pr.get("merged_at") and pr.get("merge_commit_sha") == sha), None)


def labels_of(pr: dict) -> list[str]:
    """The label names of a pull request as the GitHub API returns it."""
    return [label["name"] for label in pr.get("labels") or []]


def new_delimiter() -> str:
    """A random end marker for a multi-line $GITHUB_OUTPUT value."""
    return f"EOF_{secrets.token_hex(16)}"


def delimiter_for(values: list[str], draw: Callable[[], str] = new_delimiter) -> str:
    """A delimiter from `draw` that occurs in none of `values`; up to DELIMITER_DRAWS tries.

    Raises:
        ValueError: every draw occurred in one of the values.
    """
    for _ in range(DELIMITER_DRAWS):
        delimiter = draw()
        if not any(delimiter in value for value in values):
            return delimiter
    raise ValueError(f"release: no output delimiter after {DELIMITER_DRAWS} draws")


def outputs_for(pr: dict | None, draw: Callable[[], str] = new_delimiter) -> str:
    """The $GITHUB_OUTPUT lines for a pull request; `part` stays empty without a release:* label.

    Title and body come from the pull request author, so both are written as multi-line values
    between delimiter lines: a line break in them cannot start another output key. Number, labels
    (JSON) and part cannot hold a line break and stay single-line.
    """
    if pr is None:
        return "part=\n"
    labels = labels_of(pr)
    title, body = str(pr["title"]), pr.get("body") or ""
    delimiter = delimiter_for([title, body], draw)
    return (
        f"number={int(pr['number'])}\n"
        f"title<<{delimiter}\n{title}\n{delimiter}\n"
        f"labels={json.dumps(labels)}\n"
        f"part={part_from(labels) or ''}\n"
        f"body<<{delimiter}\n{body}\n{delimiter}\n"
    )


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


def gh_api(path: str) -> Any:
    """The parsed JSON answer of `gh api <path>`."""
    out = subprocess.run(["gh", "api", path], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def find_pr() -> int:
    """Write the pull request merged as $GITHUB_SHA to $GITHUB_OUTPUT; always exit 0."""
    sha = os.environ["GITHUB_SHA"]
    pulls = gh_api(f"repos/{os.environ['GITHUB_REPOSITORY']}/commits/{sha}/pulls")
    pr = pr_from(pulls if isinstance(pulls, list) else [], sha)
    text = outputs_for(pr)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(text)
    if pr is None or part_from(labels_of(pr)) is None:
        print(f"release: no merged pull request with a release:* label for {sha}; nothing to release")
    return 0


def release(argv: list[str]) -> int:
    """Bump, write the changelog, commit, tag, push and publish; `--dry-run` only prints."""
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


def main(argv: list[str]) -> int:
    """Dispatch on the first argument: `find-pr` or the release itself."""
    if argv[:1] == ["find-pr"]:
        return find_pr()
    return release(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
