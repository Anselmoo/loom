"""Which ref `loom.py check` diffs against when `--base` is not given.

Decision table for `config.default_base`, first hit wins:

| --base | $CI_MERGE_REQUEST_DIFF_BASE_SHA | [tool.loom] base | remotes with a HEAD   | result                      |
|--------|---------------------------------|------------------|-----------------------|-----------------------------|
| given  | any                             | any              | any                   | --base                      |
| -      | set                             | any              | any                   | the env value               |
| -      | -                               | set              | any                   | [tool.loom] base            |
| -      | -                               | -                | one (upstream)        | upstream/main               |
| -      | -                               | -                | two, one is origin    | origin/main                 |
| -      | -                               | -                | two, neither origin   | LoomError naming both       |
| -      | -                               | -                | none, origin/main ref | origin/main (main, master)  |
| -      | -                               | -                | none, one r/main ref  | <r>/main                    |
| -      | -                               | -                | none, two r/main refs | LoomError naming both       |
| -      | -                               | -                | none, local main      | main                        |
| -      | -                               | -                | none, no remote       | main                        |
| -      | -                               | -                | none, init.default... | that branch when it exists  |
| -      | -                               | -                | none, no main/master  | LoomError                   |
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import FAILING_TEST, git, loom

from loomlib import config
from loomlib.common import LoomError


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    """No CI base, and no global git config deciding init.defaultBranch."""
    monkeypatch.delenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", raising=False)
    empty = tmp_path_factory.mktemp("gitconfig") / "config"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def add_remote(repo: Path, name: str, factory: pytest.TempPathFactory, head: bool = True) -> None:
    """A bare remote outside the work tree holding main; its remote HEAD is set or deleted."""
    bare = factory.mktemp(f"remote-{name}") / "r.git"
    git(repo, "init", "-q", "--bare", str(bare))
    git(repo, "push", "-q", str(bare), "main:main")
    git(repo, "remote", "add", name, str(bare))
    git(repo, "fetch", "-q", name)
    if head:
        git(repo, "remote", "set-head", name, "main")
    else:
        git(repo, "remote", "set-head", name, "--delete")
        probe = ["git", "symbolic-ref", "--quiet", f"refs/remotes/{name}/HEAD"]
        assert subprocess.run(probe, cwd=repo, capture_output=True, check=False).returncode != 0


def closed_bead(repo: Path) -> None:
    """Closed, committed evidence for tl-b1n.1, so `check` exits 0 once it can diff."""
    assert loom.main(["open", "tl-b1n.1", "--run", FAILING_TEST]) == 0
    (repo / "src" / "feature.txt").write_text("done\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat: feature")
    assert loom.main(["close", "tl-b1n.1"]) == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "docs: evidence")


def test_check_with_only_an_upstream_remote_uses_its_head(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory)
    closed_bead(repo)
    assert loom.main(["check"]) == 0
    assert config.default_base(repo) == "upstream/main"


def test_remote_without_head_uses_its_tracking_main(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    assert config.default_base(repo) == "upstream/main"
    closed_bead(repo)
    assert loom.main(["check"]) == 0


def test_no_remote_falls_back_to_local_main(repo: Path) -> None:
    assert config.default_base(repo) == "main"
    closed_bead(repo)
    assert loom.main(["check"]) == 0


def test_repo_base_wins_over_the_remote_head(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory)
    (repo / ".loom.toml").write_text('base = "main"\n')
    assert config.default_base(repo) == "main"


def test_env_base_wins_over_the_repo_base(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".loom.toml").write_text('base = "main"\n')
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "abc123")
    assert config.default_base(repo) == "abc123"


def test_empty_env_base_is_ignored(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "")
    assert config.default_base(repo) == "main"


def test_explicit_base_wins_over_everything(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "no-such-ref")
    (repo / ".loom.toml").write_text('base = "no-such-ref-either"\n')
    closed_bead(repo)
    assert loom.main(["check", "--base", "main"]) == 0


def test_two_remotes_with_origin_prefer_origin(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory)
    add_remote(repo, "origin", tmp_path_factory)
    assert config.default_base(repo) == "origin/main"


def test_two_remotes_without_origin_are_refused(
    repo: Path, tmp_path_factory: pytest.TempPathFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    add_remote(repo, "upstream", tmp_path_factory)
    add_remote(repo, "mirror", tmp_path_factory)
    with pytest.raises(LoomError) as refused:
        config.default_base(repo)
    message = str(refused.value)
    assert "mirror/main" in message and "upstream/main" in message
    assert "[tool.loom] base" in message and "--base" in message
    closed_bead(repo)
    capsys.readouterr()
    assert loom.main(["check"]) == 1
    assert "[tool.loom] base" in capsys.readouterr().err


def test_init_default_branch_is_used_when_it_exists(repo: Path) -> None:
    git(repo, "branch", "trunk", "main")
    git(repo, "config", "init.defaultBranch", "trunk")
    assert config.default_base(repo) == "trunk"


def test_init_default_branch_that_does_not_exist_falls_back_to_main(repo: Path) -> None:
    git(repo, "config", "init.defaultBranch", "trunk")
    assert config.default_base(repo) == "main"


def test_master_is_used_without_main(repo: Path) -> None:
    git(repo, "branch", "-m", "main", "master")
    assert config.default_base(repo) == "master"


def test_no_default_branch_is_refused(repo: Path) -> None:
    git(repo, "branch", "-m", "main", "old")
    with pytest.raises(LoomError, match=r"\[tool.loom\] base"):
        config.default_base(repo)


def drop_local_main(repo: Path) -> None:
    """A CI-style checkout: only the feature branch exists locally."""
    git(repo, "update-ref", "-d", "refs/heads/main")


def test_origin_main_without_head_or_local_main(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "origin", tmp_path_factory, head=False)
    drop_local_main(repo)
    assert config.default_base(repo) == "origin/main"


def test_upstream_main_alone_without_head_or_local_main(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    drop_local_main(repo)
    assert config.default_base(repo) == "upstream/main"


def test_origin_tracking_ref_wins_over_another_remote(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    add_remote(repo, "origin", tmp_path_factory, head=False)
    drop_local_main(repo)
    assert config.default_base(repo) == "origin/main"


def test_origin_master_is_used_when_origin_has_no_main(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    add_remote(repo, "origin", tmp_path_factory, head=False)
    git(repo, "update-ref", "refs/remotes/origin/master", "refs/remotes/origin/main")
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    drop_local_main(repo)
    assert config.default_base(repo) == "origin/master"


def test_origin_main_wins_over_origin_master(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "origin", tmp_path_factory, head=False)
    git(repo, "update-ref", "refs/remotes/origin/master", "refs/remotes/origin/main")
    drop_local_main(repo)
    assert config.default_base(repo) == "origin/main"


def test_two_tracking_refs_without_origin_are_refused(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    add_remote(repo, "mirror", tmp_path_factory, head=False)
    drop_local_main(repo)
    with pytest.raises(LoomError) as refused:
        config.default_base(repo)
    message = str(refused.value)
    assert "mirror/main" in message and "upstream/main" in message and "[tool.loom] base" in message


def test_remote_head_on_a_non_main_branch_wins_over_its_main(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    add_remote(repo, "upstream", tmp_path_factory, head=False)
    git(repo, "push", "-q", "upstream", "main:develop")
    git(repo, "fetch", "-q", "upstream")
    git(repo, "remote", "set-head", "upstream", "develop")
    assert config.default_base(repo) == "upstream/develop"
