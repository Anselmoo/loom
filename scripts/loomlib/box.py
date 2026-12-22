"""Blind boxes: the answer is packed before the work and opened after the result is fixed.

`pack` encrypts an answer with the external program `age` for the public key of a holder and
writes <root>/boxes/<id>.age and <id>.toml. `open` refuses until a result is committed after
the box, and pushed when a remote exists; then it logs who opened the box and why. `check` is
the CI gate: it compares the box, its record and the order of the commits with Git history.

What this shows: the box and its rule did not change since they were committed, and the result
was committed before the logged opening. What it cannot show: that nobody opened a copy with
the key. A decrypted copy leaves no trace in the file, so that rests on the holder.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tomllib
from pathlib import Path

from .common import LoomError, blob_of, dump_toml, head, now, sh

BOX_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
PUBLIC_KEY = re.compile(r"age1[a-z0-9]+")
PACKED = ("schema", "box", "question", "rule", "holder", "recipient", "box_sha256", "payload_sha256", "packed_at")


def boxes_dir(root: Path) -> Path:
    return root / "boxes"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _age(args: list[str], data: bytes | None = None) -> bytes:
    """Run `age`; without `data` it inherits stdin, so an identity can be piped in."""
    program = shutil.which("age")
    if program is None:
        raise LoomError("the program `age` is not on PATH; install it (https://age-encryption.org) and run again")
    out = subprocess.run([program, *args], input=data, capture_output=True)
    if out.returncode != 0:
        raise LoomError(f"age failed: {out.stderr.decode(errors='replace').strip()}")
    return out.stdout


def _parse(text: str) -> dict | None:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None


def _ancestor(repo: Path, older: str, newer: str) -> bool:
    """True when `older` is a commit strictly before `newer`."""
    if older == newer:
        return False
    out = subprocess.run(["git", "merge-base", "--is-ancestor", older, newer], cwd=repo, capture_output=True)
    return out.returncode == 0


def _history(repo: Path, path: Path) -> list[tuple[str, dict | None]]:
    """(commit, record) for every commit that changed the record, oldest first."""
    rel = path.relative_to(repo).as_posix()
    commits = sh(["git", "log", "--topo-order", "--reverse", "--format=%H", "--", rel], repo, check=False)
    return [(sha, _parse(sh(["git", "show", f"{sha}:{rel}"], repo, check=False))) for sha in commits.splitlines()]


def _openings(record: dict | None) -> list[dict]:
    found = (record or {}).get("opened", [])
    return found if isinstance(found, list) else []


def problems_of(repo: Path, root: Path, box: str) -> list[str]:
    """What is wrong with one box; an empty list when nothing is."""
    path = boxes_dir(root) / f"{box}.toml"
    if not path.is_file():
        return ["the record is missing"]
    record = _parse(path.read_text(encoding="utf-8"))
    if record is None:
        return ["the record is not readable TOML"]
    problems = []
    sealed = boxes_dir(root) / f"{box}.age"
    if not sealed.is_file():
        problems.append("the box file is missing")
    elif _sha256(sealed.read_bytes()) != record.get("box_sha256"):
        problems.append("the box file changed: its hash differs from box_sha256")
    history = _history(repo, path)
    if history:
        first = history[0][1] or {}
        problems += [f"{key} changed after packing" for key in PACKED if record.get(key) != first.get(key)]
    versions = [*history, ("", record)]
    for (_, before), (_, after) in zip(versions, versions[1:], strict=False):
        logged = _openings(before)
        if _openings(after)[: len(logged)] != logged:
            problems.append("a logged opening was removed or changed")
            break
    for index, entry in enumerate(_openings(record)):
        problems += _opening_problems(repo, versions, index, entry)
    return problems


def _opening_problems(repo: Path, versions: list[tuple[str, dict | None]], index: int, entry: dict) -> list[str]:
    result, sha, blob = (str(entry.get(key, "")) for key in ("result", "result_sha", "result_blob"))
    name = f"opening {index + 1}"
    opened_in = next((commit for commit, seen in versions if len(_openings(seen)) > index), "")
    # An opening that is not committed yet comes after everything HEAD holds.
    before = _ancestor(repo, sha, opened_in) if opened_in else sha == head(repo) or _ancestor(repo, sha, "HEAD")
    problems = []
    if not sha or not before:
        problems.append(f"{name}: the result commit {sha[:12]} is not before the opening")
    elif not _ancestor(repo, versions[0][0], sha):
        problems.append(f"{name}: the result was committed before the box")
    if sh(["git", "rev-parse", f"{sha}:{result}"], repo, check=False) != blob:
        problems.append(f"{name}: {result} in the result commit is not the result that was logged")
    if blob_of(repo, result) != blob:
        problems.append(f"{name}: {result} changed after the opening; put a correction in a new file")
    return problems


def box_ids(repo: Path, root: Path) -> list[str]:
    """Every box in the folder or in the history of HEAD, so a deleted box is still checked."""
    folder = boxes_dir(root)
    names = {path.stem for path in folder.glob("*") if path.suffix in (".toml", ".age")}
    try:
        rel = folder.relative_to(repo).as_posix()
    except ValueError:
        return sorted(names)
    added = sh(["git", "log", "--diff-filter=A", "--name-only", "--format=", "--", rel], repo, check=False)
    names |= {Path(line).stem for line in added.splitlines() if line.endswith(".toml")}
    return sorted(names)


def _is_shallow(repo: Path) -> bool:
    return sh(["git", "rev-parse", "--is-shallow-repository"], repo) == "true"


def _required(args: argparse.Namespace, *names: str) -> None:
    for name in names:
        if not getattr(args, name).strip():
            raise LoomError(f"--{name} is empty")


def cmd_box_pack(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if not BOX_ID.fullmatch(args.box):
        raise LoomError("a box id has letters, digits, dots, dashes and underscores, and starts with a letter or digit")
    _required(args, "question", "rule", "holder")
    if not PUBLIC_KEY.fullmatch(args.recipient):
        raise LoomError("--recipient takes the holder's public key, which starts with age1; never pass a private key")
    answer = Path(args.answer).resolve()
    if not answer.is_file():
        raise LoomError(f"no answer file {args.answer}")
    if answer.is_relative_to(repo.resolve()):
        raise LoomError("the answer lies inside the repo, where the blind run can read it; move it out and pack again")
    if args.box in box_ids(repo, root):
        raise LoomError(f"box {args.box} exists; a new answer needs a new id")
    # The nonce keeps a short answer from being guessed by hashing candidates.
    content = base64.b64encode(answer.read_bytes()).decode()
    payload = json.dumps({"nonce": secrets.token_hex(32), "answer": content}).encode()
    folder = boxes_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    sealed = folder / f"{args.box}.age"
    try:
        _age(["-r", args.recipient, "-o", str(sealed)], payload)
    except LoomError:
        sealed.unlink(missing_ok=True)
        raise
    record = {
        "schema": 1,
        "box": args.box,
        "question": args.question,
        "rule": args.rule,
        "holder": args.holder,
        "recipient": args.recipient,
        "box_sha256": _sha256(sealed.read_bytes()),
        "payload_sha256": _sha256(payload),
        "packed_at": now(),
    }
    (folder / f"{args.box}.toml").write_text(dump_toml(record), encoding="utf-8")
    print(f"box {args.box} packed for {args.holder}; commit {folder.relative_to(repo)}/ before the blind run starts")
    print(f"the readable answer is still at {args.answer}; loom does not delete it")
    return 0


def _fixed_result(repo: Path, path: str) -> tuple[str, str]:
    """The repo path of a committed, unchanged result and the last commit that changed it."""
    full = (Path.cwd() / path).resolve()
    if not full.is_relative_to(repo.resolve()):
        raise LoomError(f"the result {path} lies outside the repo; commit the result first")
    rel = full.relative_to(repo.resolve()).as_posix()
    sha = sh(["git", "log", "-1", "--format=%H", "--", rel], repo, check=False)
    if not sha or not full.is_file() or sh(["git", "status", "--porcelain", "--", rel], repo):
        raise LoomError(f"{rel} is not committed as it stands; commit the result before you open the box")
    if sh(["git", "remote"], repo) and not sh(["git", "branch", "-r", "--contains", sha], repo):
        raise LoomError(f"the result commit {sha[:12]} is on no remote; push it before you open the box")
    return rel, sha


def _answer_in(payload: bytes, expected: str) -> bytes:
    if _sha256(payload) != expected:
        raise LoomError("the content of the box does not match payload_sha256; the box is not the one that was packed")
    return base64.b64decode(json.loads(payload)["answer"])


def cmd_box_open(args: argparse.Namespace, repo: Path, root: Path) -> int:
    _required(args, "by", "why")
    path = boxes_dir(root) / f"{args.box}.toml"
    if args.box not in box_ids(repo, root):
        raise LoomError(f"no box {args.box} in {boxes_dir(root)}")
    if _is_shallow(repo):
        raise LoomError("this clone is shallow, so the order of the commits is unknown; run `git fetch --unshallow`")
    problems = problems_of(repo, root, args.box)
    if problems:
        raise LoomError(f"box {args.box} is not intact: {'; '.join(problems)}")
    history = _history(repo, path)
    if not history:
        raise LoomError(f"box {args.box} is not committed; the order of box and result cannot be shown")
    result, sha = _fixed_result(repo, args.result)
    if not _ancestor(repo, history[0][0], sha):
        raise LoomError(f"{result} was committed before the box or with it; the blind run comes after the box")
    out = Path(args.out)
    if out.exists() or not out.resolve().parent.is_dir():
        raise LoomError(f"--out {args.out} exists or its folder is missing")
    record = tomllib.loads(path.read_text(encoding="utf-8"))
    payload = _age(["-d", "-i", args.identity, str(boxes_dir(root) / f"{args.box}.age")])
    answer = _answer_in(payload, record["payload_sha256"])
    entry = {
        "at": now(),
        "by": args.by,
        "why": args.why,
        "result": result,
        "result_sha": sha,
        "result_blob": blob_of(repo, result),
    }
    # The log comes first: an opening without a log entry is the failure this command exists to prevent.
    path.write_text(dump_toml({**record, "opened": [*_openings(record), entry]}), encoding="utf-8")
    with os.fdopen(os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(answer)
    print(f"box {args.box} opened by {args.by}; answer in {args.out}")
    print(f"rule: {record['rule']}")
    print(f"commit {path.relative_to(repo)} now, in a commit of its own")
    return 0


def cmd_box_check(args: argparse.Namespace, repo: Path, root: Path) -> int:
    ids = box_ids(repo, root)
    if not ids:
        print("loom box check: no boxes")
        return 0
    if _is_shallow(repo):
        raise LoomError("this clone is shallow, so the order of the commits is unknown; fetch the full history")
    failed = False
    for box in ids:
        problems = problems_of(repo, root, box)
        for problem in problems:
            print(f"loom box check FAILED: {box}: {problem}")
        failed = failed or bool(problems)
        if not problems:
            times = len(_openings(tomllib.loads((boxes_dir(root) / f"{box}.toml").read_text(encoding="utf-8"))))
            state = f"opened {times} time{'s' if times > 1 else ''}, after the result" if times else "closed"
            print(f"loom box check: {box} intact, {state}")
    return 1 if failed else 0
