"""POC — not production code, may be deleted.

Overrides are scoped, logged and expire; the config order is /config, hook cache, repo, default.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from conftest import bash, edit, git, hook, loom

UTC = dt.UTC


def override(*args: str) -> int:
    return loom.main(["override", "--who", "owner", "--why", "hotfix during incident", *args])


def test_override_for_a_path_lets_the_edit_through_and_says_so(repo: Path) -> None:
    assert override("--paths", "src/hot/", "--hours", "2") == 0
    result = edit(repo, "src/hot/x.py")
    assert result.code == 0
    assert "override" in json.loads(result.stdout)["systemMessage"]
    assert edit(repo, "src/other.py").code == 2  # scope is the path, not everything


def test_override_needs_a_scope_and_an_expiry(repo: Path) -> None:
    assert loom.main(["override", "--who", "a", "--why", "b", "--hours", "1"]) == 1
    assert loom.main(["override", "--who", "a", "--why", "b", "--all"]) == 1
    assert override("--all", "--expires", "2001-01-01") == 1  # in the past


def test_expired_override_no_longer_applies(repo: Path) -> None:
    (repo / "loom" / "overrides.toml").write_text(
        '[[override]]\nwho = "a"\nwhy = "b"\nexpires = "2001-01-01T00:00:00Z"\nscope = "all"\n'
    )
    assert edit(repo, "src/x.py").code == 2


def test_override_without_expiry_is_invalid_and_listed(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "loom" / "overrides.toml").write_text('[[override]]\nwho = "a"\nwhy = "b"\nscope = "all"\n')
    assert edit(repo, "src/x.py").code == 2
    loom.main(["status"])
    assert "INVALID override" in capsys.readouterr().out


def test_override_for_a_branch_covers_commits(repo: Path) -> None:
    assert override("--branch", "slice/*", "--hours", "1") == 0
    (repo / "src" / "f.txt").write_text("x\n")
    git(repo, "add", "src")
    assert bash(repo, 'git commit -m "fix: hot"').code == 0


@pytest.mark.parametrize(
    "text, now, active",
    [
        ("2026-12-12", dt.datetime(2026, 12, 12, 23, 59, tzinfo=UTC), True),  # date lasts the day
        ("2026-12-12", dt.datetime(2026, 12, 13, 0, 0, tzinfo=UTC), False),
        ("2026-12-12T18:00:00", dt.datetime(2026, 12, 12, 17, 59, tzinfo=UTC), True),  # naive = UTC
        ("2026-12-12T18:00:00+02:00", dt.datetime(2026, 12, 12, 16, 30, tzinfo=UTC), False),
        ("", dt.datetime(2000, 1, 1, tzinfo=UTC), False),  # missing: never active
        ("next week", dt.datetime(2000, 1, 1, tzinfo=UTC), False),  # unreadable: never active
    ],
)
def test_expiry_rule(text: str, now: dt.datetime, active: bool) -> None:
    from loomlib.overrides import Override

    entry = Override(who="a", why="b", expires=text, paths=(), branch="", scope="all")
    assert entry.active(now) is active


# ---------------------------------------------------------------- config order


def test_config_option_beats_repo(repo: Path) -> None:
    (repo / "pyproject.toml").write_text('[tool.loom]\nenforce = "warn"\n')
    assert edit(repo, "src/x.py", enforce="block").code == 2  # the person's /config choice wins


def test_enforce_takes_the_stricter_of_person_and_repo(repo: Path) -> None:
    (repo / "pyproject.toml").write_text('[tool.loom]\nenforce = "block"\n')
    assert edit(repo, "src/x.py", enforce="warn").code == 2  # a saved default cannot loosen the repo
    (repo / "pyproject.toml").write_text('[tool.loom]\nenforce = "off"\n')
    assert edit(repo, "src/x.py", enforce="block").code == 2  # a repo cannot loosen the person


def test_empty_option_leaves_the_repo_value(repo: Path) -> None:
    (repo / "pyproject.toml").write_text('[tool.loom]\nwatch = ["crates/"]\n')
    assert edit(repo, "crates/a/lib.rs", watch="").code == 2
    assert edit(repo, "src/x.py", watch="").code == 0


def test_repo_fills_what_the_person_left_unset(repo: Path) -> None:
    (repo / "pyproject.toml").write_text('[tool.loom]\nenforce = "block"\nwatch = ["crates/"]\n')
    assert edit(repo, "crates/a/lib.rs", enforce=None).code == 2
    assert edit(repo, "src/x.py", enforce=None).code == 0


def test_cli_sees_the_options_a_hook_saw(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    hook(repo, "session-start", {"source": "startup"}, enforce="block", watch="lib/")
    capsys.readouterr()
    loom.main(["status"])
    out = capsys.readouterr().out
    assert "enforce = block (/config (cached by hook))" in out
    assert "watch = lib/ (/config (cached by hook))" in out
    hook(repo, "session-start", {"source": "startup"}, enforce=None)  # options unset again
    loom.main(["status"])
    assert "enforce = warn (default)" in capsys.readouterr().out
