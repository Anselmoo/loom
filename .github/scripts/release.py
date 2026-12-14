"""Release from a merged pull request that carries a release:patch, release:minor or release:major label.

.github/workflows/release.yml runs on every push to main and calls this script three times:

- `find-pr` looks up the pull request merged as $GITHUB_SHA (`gh api .../commits/<sha>/pulls`) and
  appends number, title, labels, part and body to $GITHUB_OUTPUT. A push without a merged pull
  request, or one without a release:* label, writes an empty `part` and the release stops there.
- `wait-tox` polls the check runs of $GITHUB_SHA until the latest `tox` run has finished; it exits 0
  only on success, so a red or missing CI run never releases.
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
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("major", "minor", "patch")  # highest first: two labels release the higher one
VERSION_FILES = {
    ".claude-plugin/plugin.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    ".claude-plugin/marketplace.json": r'("version":\s*")(\d+\.\d+\.\d+)(")',
    "pyproject.toml": r'^(version\s*=\s*")(\d+\.\d+\.\d+)(")',
    "CITATION.cff": r"^(version:\s*)(\d+\.\d+\.\d+)()",
}
TOX_POLL_SECONDS = 30
TOX_POLLS = 40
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


def outputs_for(pr: dict | None, delimiter: str) -> str:
    """The $GITHUB_OUTPUT lines for a pull request; `part` stays empty without a release:* label.

    The body is written as a multi-line value between `delimiter` lines, so the delimiter must not
    occur in it.
    """
    if pr is None:
        return "part=\n"
    labels = labels_of(pr)
    body = pr.get("body") or ""
    if delimiter in body:
        raise ValueError("release: output delimiter occurs in the pull request body")
    return (
        f"number={pr['number']}\n"
        f"title={pr['title']}\n"
        f"labels={json.dumps(labels)}\n"
        f"part={part_from(labels) or ''}\n"
        f"body<<{delimiter}\n{body}\n{delimiter}\n"
    )


def tox_state(check_runs: dict) -> str:
    """'success', 'wait' or the failing conclusion of the latest 'tox' check run; 'missing' without one.

    Any run that has not completed yet (queued runs have no start time) means 'wait'; otherwise the
    run that started last decides.
    """
    runs = check_runs.get("check_runs") or []
    if not runs:
        return "missing"
    if any(run.get("status") != "completed" for run in runs):
        return "wait"
    latest = max(runs, key=lambda run: run.get("started_at") or "")
    return latest.get("conclusion") or "missing"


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
    delimiter = f"EOF_{secrets.token_hex(16)}"
    text = outputs_for(pr, delimiter)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(text)
    if pr is None or part_from(labels_of(pr)) is None:
        print(f"release: no merged pull request with a release:* label for {sha}; nothing to release")
    return 0


def wait_tox(polls: int = TOX_POLLS, seconds: float = TOX_POLL_SECONDS) -> int:
    """Wait for the latest 'tox' check run on $GITHUB_SHA; exit 0 only when it succeeded."""
    sha = os.environ["GITHUB_SHA"]
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/commits/{sha}/check-runs?check_name=tox&filter=latest"
    state = "missing"
    for poll in range(polls):
        if poll:
            time.sleep(seconds)
        state = tox_state(gh_api(path))
        if state == "success":
            print(f"release: tox on {sha} succeeded")
            return 0
        if state not in ("wait", "missing"):
            break
    if state == "wait":
        state = "still running"
    print(f"::error::not releasing: tox on {sha} is '{state}'")
    return 1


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
    """Dispatch on the first argument: `find-pr`, `wait-tox`, or the release itself."""
    if argv[:1] == ["find-pr"]:
        return find_pr()
    if argv[:1] == ["wait-tox"]:
        return wait_tox()
    return release(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
