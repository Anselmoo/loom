"""Blind boxes: an answer is packed before the work, and opened only after the result is fixed.

`age` is not installed in CI, so most tests put a small stand-in on PATH: it reverses the
payload behind a header and refuses a wrong key or a changed body. The tests marked
`needs_age` run the real program where it exists.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import git, loom

from loomlib.common import dump_toml

STAND_IN = """#!{python}
import hashlib, sys
args = sys.argv[1:]
if "-d" in args:
    identity = args[args.index("-i") + 1]
    key = (sys.stdin.read() if identity == "-" else open(identity).read()).strip()
    head, digest, body = open(args[-1], "rb").read().split(b"\\n", 2)
    if head.decode() != key.replace("SECRET-", ""):
        sys.exit("age: error: no identity matched any of the recipients")
    if digest.decode() != hashlib.sha256(body).hexdigest():
        sys.exit("age: error: failed to decrypt and authenticate payload chunk")
    sys.stdout.buffer.write(body[::-1])
else:
    recipient, out = args[args.index("-r") + 1], args[args.index("-o") + 1]
    if recipient == "age1broken":
        sys.exit("age: error: malformed recipient")
    body = sys.stdin.buffer.read()[::-1]
    data = recipient.encode() + b"\\n" + hashlib.sha256(body).hexdigest().encode() + b"\\n" + body
    open(out, "wb").write(data)
"""
RECIPIENT = "age1holder"
ANSWER = b"notes.txt has 42 lines\n"
needs_age = pytest.mark.skipif(shutil.which("age") is None, reason="age is not installed")
REAL_AGE = shutil.which("age")


@pytest.fixture
def outside(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder outside the repo with the answer, the holder's key and the stand-in for age."""
    folder = tmp_path_factory.mktemp("outside")
    (folder / "answer.txt").write_bytes(ANSWER)
    (folder / "key.txt").write_text("SECRET-age1holder\n")
    tools = folder / "bin"
    tools.mkdir()
    (tools / "age").write_text(STAND_IN.replace("{python}", sys.executable))
    (tools / "age").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:/usr/bin:/bin")
    return folder


def pack(outside: Path, box: str = "tally-count", recipient: str = RECIPIENT, answer: str = "answer.txt") -> int:
    return loom.main(
        ["box", "pack", box, "--answer", str(outside / answer), "--question", "How many lines has notes.txt?"]
        + ["--rule", "the count is equal", "--holder", "h", "--recipient", recipient]
    )


def unpack(outside: Path, *extra: str, result: str = "result.txt", key: str = "key.txt") -> int:
    return loom.main(
        ["box", "open", "tally-count", "--result", result, "--identity", str(outside / key)]
        + ["--by", "t", "--why", "scoring", "--out", str(outside / "opened.txt"), *extra]
    )


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


def record_file(repo: Path) -> Path:
    return repo / "loom" / "boxes" / "tally-count.toml"


def record(repo: Path) -> dict:
    return tomllib.loads(record_file(repo).read_text())


def rewrite(repo: Path, **fields: object) -> None:
    record_file(repo).write_text(dump_toml({**record(repo), **fields}))


@pytest.fixture
def packed(repo: Path, outside: Path) -> Path:
    assert pack(outside) == 0
    commit(repo, "chore: pack the box")
    return repo


@pytest.fixture
def answered(packed: Path) -> Path:
    (packed / "result.txt").write_text("42\n")
    commit(packed, "feat: the blind result")
    return packed


@pytest.fixture
def opened(answered: Path, outside: Path) -> Path:
    assert unpack(outside) == 0
    commit(answered, "chore: open the box")
    return answered


# pack


def test_pack_stores_hashes_and_no_answer(repo: Path, outside: Path) -> None:
    assert pack(outside) == 0
    data = record(repo)
    box = repo / "loom" / "boxes" / "tally-count.age"
    assert data["box_sha256"] == hashlib.sha256(box.read_bytes()).hexdigest()
    assert (data["question"], data["rule"], data["holder"]) == (
        "How many lines has notes.txt?",
        "the count is equal",
        "h",
    )
    assert ANSWER.decode().strip() not in record_file(repo).read_text()


def test_payload_hash_cannot_be_guessed_from_the_answer(repo: Path, outside: Path) -> None:
    """The nonce inside the box: the same short answer gives another hash each time."""
    assert pack(outside, "one") == 0 and pack(outside, "two") == 0
    hashes = [
        tomllib.loads((repo / "loom" / "boxes" / f"{name}.toml").read_text())["payload_sha256"]
        for name in ("one", "two")
    ]
    assert hashes[0] != hashes[1]
    assert hashlib.sha256(ANSWER).hexdigest() not in hashes


def test_pack_refuses_an_answer_inside_the_repo(repo: Path, outside: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "answer.txt").write_bytes(ANSWER)
    assert pack(repo) == 1
    assert "inside the repo" in capsys.readouterr().err
    assert not (repo / "loom" / "boxes").exists()


def test_pack_refuses_a_second_box_with_the_same_id(packed: Path, outside: Path) -> None:
    before = record_file(packed).read_bytes()
    assert pack(outside) == 1
    assert record_file(packed).read_bytes() == before


@pytest.mark.parametrize("box", ["../up", ".hidden", "a/b", ""])
def test_pack_refuses_an_id_that_is_no_file_name(repo: Path, outside: Path, box: str) -> None:
    assert pack(outside, box) == 1


@pytest.mark.parametrize("recipient", ["AGE-SECRET-KEY-1ABC", "somebody"])
def test_pack_refuses_what_is_no_public_key(
    repo: Path, outside: Path, recipient: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A private key is refused without printing it."""
    assert pack(outside, recipient=recipient) == 1
    assert recipient not in capsys.readouterr().err


def test_pack_leaves_nothing_behind_when_age_fails(repo: Path, outside: Path) -> None:
    assert pack(outside, recipient="age1broken") == 1
    assert not list((repo / "loom").glob("boxes/*"))


def test_pack_names_age_when_it_is_missing(
    repo: Path, outside: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert pack(outside) == 1
    assert "age" in capsys.readouterr().err


def test_pack_refuses_a_missing_answer(repo: Path, outside: Path) -> None:
    assert pack(outside, answer="nothing.txt") == 1


def test_pack_refuses_empty_text(repo: Path, outside: Path) -> None:
    args = ["box", "pack", "x", "--answer", str(outside / "answer.txt"), "--recipient", RECIPIENT]
    assert loom.main([*args, "--question", " ", "--rule", "r", "--holder", "h"]) == 1


# open


def test_open_writes_the_answer_and_logs_it(answered: Path, outside: Path) -> None:
    result_sha = git(answered, "rev-parse", "HEAD").strip()
    assert unpack(outside) == 0
    assert (outside / "opened.txt").read_bytes() == ANSWER
    (entry,) = record(answered)["opened"]
    assert (entry["by"], entry["why"], entry["result"]) == ("t", "scoring", "result.txt")
    assert entry["result_sha"] == result_sha


def test_open_refuses_without_a_committed_result(
    packed: Path, outside: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (packed / "result.txt").write_text("42\n")
    assert unpack(outside) == 1
    assert "commit the result" in capsys.readouterr().err
    assert not (outside / "opened.txt").exists()
    assert "opened" not in record(packed)


def test_open_refuses_a_result_edited_after_its_commit(answered: Path, outside: Path) -> None:
    (answered / "result.txt").write_text("43\n")
    assert unpack(outside) == 1


def test_open_refuses_a_result_older_than_the_box(
    repo: Path, outside: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "result.txt").write_text("42\n")
    commit(repo, "feat: a result before the box")
    assert pack(outside) == 0
    commit(repo, "chore: pack the box")
    assert unpack(outside) == 1
    assert "before the box" in capsys.readouterr().err


def test_open_refuses_a_box_that_was_never_committed(repo: Path, outside: Path) -> None:
    assert pack(outside) == 0
    (repo / "result.txt").write_text("42\n")
    git(repo, "add", "result.txt")
    git(repo, "commit", "-qm", "feat: result")
    assert unpack(outside) == 1


def test_open_wants_the_result_pushed_when_a_remote_exists(
    answered: Path, outside: Path, tmp_path_factory: pytest.TempPathFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    remote = tmp_path_factory.mktemp("remote")
    git(remote, "init", "-q", "--bare")
    git(answered, "remote", "add", "origin", str(remote))
    assert unpack(outside) == 1
    assert "push" in capsys.readouterr().err
    git(answered, "push", "-q", "origin", "HEAD")
    assert unpack(outside) == 0


def test_open_with_a_wrong_key_logs_nothing(answered: Path, outside: Path) -> None:
    (outside / "wrong.txt").write_text("SECRET-age1other\n")
    assert unpack(outside, key="wrong.txt") == 1
    assert "opened" not in record(answered)


def test_open_refuses_a_changed_box(answered: Path, outside: Path) -> None:
    box = answered / "loom" / "boxes" / "tally-count.age"
    box.write_bytes(box.read_bytes() + b"x")
    assert unpack(outside) == 1


def test_open_refuses_an_out_file_that_exists(answered: Path, outside: Path) -> None:
    (outside / "opened.txt").write_text("mine\n")
    assert unpack(outside) == 1
    assert (outside / "opened.txt").read_text() == "mine\n"


def test_open_refuses_a_payload_that_does_not_match_its_hash(answered: Path, outside: Path) -> None:
    rewrite(answered, payload_sha256="0" * 64)
    assert unpack(outside) == 1
    assert not (outside / "opened.txt").exists()


def test_open_names_an_unknown_box(repo: Path, outside: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert unpack(outside) == 1
    assert "no box" in capsys.readouterr().err


# check


def test_check_without_boxes_passes(repo: Path) -> None:
    assert loom.main(["box", "check"]) == 0


def test_check_passes_through_the_whole_life(repo: Path, outside: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert pack(outside) == 0
    assert loom.main(["box", "check"]) == 0
    commit(repo, "chore: pack the box")
    (repo / "result.txt").write_text("42\n")
    commit(repo, "feat: the blind result")
    assert loom.main(["box", "check"]) == 0
    assert "closed" in capsys.readouterr().out
    assert unpack(outside) == 0
    assert loom.main(["box", "check"]) == 0
    commit(repo, "chore: open the box")
    capsys.readouterr()
    assert loom.main(["box", "check"]) == 0
    assert "opened 1 time" in capsys.readouterr().out


def test_check_fails_on_one_changed_byte(packed: Path) -> None:
    box = packed / "loom" / "boxes" / "tally-count.age"
    data = bytearray(box.read_bytes())
    data[-1] ^= 1
    box.write_bytes(data)
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_the_box_file_is_gone(packed: Path) -> None:
    (packed / "loom" / "boxes" / "tally-count.age").unlink()
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_the_record_is_gone(packed: Path) -> None:
    record_file(packed).unlink()
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_box_and_hash_were_swapped_together(
    packed: Path, outside: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    box = packed / "loom" / "boxes" / "tally-count.age"
    box.write_bytes(b"another box")
    rewrite(packed, box_sha256=hashlib.sha256(b"another box").hexdigest())
    commit(packed, "chore: swap")
    assert loom.main(["box", "check"]) == 1
    assert "box_sha256" in capsys.readouterr().out


def test_check_fails_when_the_rule_changed_after_packing(packed: Path) -> None:
    rewrite(packed, rule="off by one is fine")
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_the_result_changed_after_opening(opened: Path) -> None:
    (opened / "result.txt").write_text("41\n")
    commit(opened, "fix: a better result")
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_the_result_commit_is_not_before_the_opening(
    opened: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (opened / "late.txt").write_text("42\n")
    late = commit(opened, "feat: a late result")
    (entry,) = record(opened)["opened"]
    blob = git(opened, "rev-parse", "HEAD:late.txt").strip()
    rewrite(opened, opened=[{**entry, "result": "late.txt", "result_sha": late, "result_blob": blob}])
    commit(opened, "chore: point to the late result")
    assert loom.main(["box", "check"]) == 1
    assert "opening" in capsys.readouterr().out


def test_check_fails_when_result_and_opening_share_a_commit(packed: Path, outside: Path) -> None:
    (packed / "result.txt").write_text("42\n")
    commit(packed, "feat: result")
    assert unpack(outside) == 0
    git(packed, "add", "-A")
    git(packed, "commit", "-q", "--amend", "-m", "feat: result and opening squashed")
    assert loom.main(["box", "check"]) == 1


def test_check_fails_when_an_opening_was_removed(opened: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = record(opened)
    del data["opened"]
    record_file(opened).write_text(dump_toml(data))
    commit(opened, "chore: tidy")
    assert loom.main(["box", "check"]) == 1
    assert "removed" in capsys.readouterr().out


def test_check_fails_on_an_unreadable_record(packed: Path) -> None:
    record_file(packed).write_text("not toml")
    assert loom.main(["box", "check"]) == 1


def test_check_refuses_a_shallow_clone(
    packed: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without history the order cannot be judged, so a shallow CI checkout must not pass."""
    (packed / "more.txt").write_text("x\n")
    commit(packed, "chore: more")
    clone = tmp_path_factory.mktemp("clone") / "c"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{packed}", str(clone)], check=True)
    monkeypatch.chdir(clone)
    assert loom.main(["box", "check"]) == 1


# the real program


@needs_age
def test_real_age_round_trip(repo: Path, outside: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert REAL_AGE is not None
    monkeypatch.setenv("PATH", f"{Path(REAL_AGE).parent}:/usr/bin:/bin")
    key = outside / "real.txt"
    subprocess.run(["age-keygen", "-o", str(key)], check=True, capture_output=True)
    public = subprocess.run(["age-keygen", "-y", str(key)], check=True, capture_output=True, text=True).stdout.strip()
    assert pack(outside, recipient=public) == 0
    commit(repo, "chore: pack the box")
    (repo / "result.txt").write_text("42\n")
    commit(repo, "feat: the blind result")
    assert unpack(outside, key="real.txt") == 0
    assert (outside / "opened.txt").read_bytes() == ANSWER
    commit(repo, "chore: open the box")
    assert loom.main(["box", "check"]) == 0
