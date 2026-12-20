"""POC — not production code, may be deleted.

Evidence per bead (schema evidence/2): <root>/evidence/<bead>/record.toml, which keeps the last
40 output lines of every run, plus verdict.md. Work state stays in beads; this keeps the proof.

open, close and amend run the developer's acceptance command through the shell on the
developer's machine. check, seal, park and the guard never execute a command from a record.
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from . import overrides
from .beads import bead_from_branch, read_bead, store_items
from .common import LoomError, blob_of, current_branch, dump_toml, head, now, run_shell, sh
from .config import default_base
from .coordination import binding, verify_record
from .locks import broken_locks, lock_problems, lock_tests, source_hashes, unlocked_functions
from .scope import classify, generated_outside, store_item

SCHEMA = "evidence/2"
READABLE_SCHEMAS = ("evidence/1", SCHEMA)  # past runs stay checkable
TAIL_LINES = 40
MAX_CLOSE_RUNS = 2  # at most two closes, then park
MAX_BLOCKING = 2  # park plus claim resets close runs, so the verdict history caps the rounds
VERDICTS = ("PASS", "CONCERNS", "BLOCKING")


def tail(output: str) -> str:
    """The last TAIL_LINES lines of a command's output: enough to judge, small enough to keep."""
    return "\n".join(output.splitlines()[-TAIL_LINES:]) + "\n"


def record_path(root: Path, bead: str) -> Path:
    return root / "evidence" / bead / "record.toml"


def load_record(root: Path, bead: str) -> dict:
    path = record_path(root, bead)
    if not path.is_file():
        raise LoomError(f"no evidence for {bead}: run `loom.py open {bead}` first")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def try_record(root: Path, bead: str) -> dict | None:
    try:
        return load_record(root, bead)
    except (LoomError, tomllib.TOMLDecodeError):
        return None


def save_record(root: Path, record: dict) -> None:
    record_path(root, record["bead"]).write_text(dump_toml(record), encoding="utf-8")


def is_open(record: dict | None) -> bool:
    """Opened, not yet closed, not parked."""
    return bool(record) and "after" not in record and "park" not in record


def after_passes(record: dict | None) -> bool:
    after = (record or {}).get("after")
    return bool(after) and after.get("exit") == 0 and after.get("neighbour_exit", 0) == 0


def fingerprint(repo: Path, files: list[str]) -> list[str]:
    """`path:blob` per file, so a later commit can be matched to what close saw."""
    return [f"{p}:{blob_of(repo, p)}" for p in sorted(files)]


def existed_at(repo: Path, sha: str, path: str) -> bool:
    """True when path is a file in commit sha; an unknown sha counts as True (nothing proven)."""
    found = subprocess.run(["git", "ls-tree", "--name-only", sha, "--", path], cwd=repo, capture_output=True, text=True)
    return found.returncode != 0 or bool(found.stdout.strip())


# ---------------------------------------------------------------- open


def open_record(
    repo: Path,
    root: Path,
    bead_id: str,
    run: str,
    neighbour: str = "",
    predict: list[str] | None = None,
    expect_pass: bool = False,
) -> int:
    bead = read_bead(repo, bead_id, root)
    folder = root / "evidence" / bead_id
    if record_path(root, bead_id).exists():
        raise LoomError(f"evidence for {bead_id} is already open: {folder}")
    if not run.strip():
        raise LoomError(
            f"{bead_id} has no acceptance command: pass --run or set it with "
            f"`bd update {bead_id} --acceptance '`<command>`'`"
        )
    pin = binding(repo, root)
    code, output = run_shell(run, repo)
    if code == 0 and not expect_pass:
        raise LoomError(
            "the acceptance command already passes before any change, so it proves nothing.\n"
            "Write the failing test first, or pass --expect-pass for a characterization."
        )
    if code != 0 and expect_pass:
        raise LoomError("--expect-pass was given but the command fails before any change")
    record = {
        "schema": SCHEMA,
        "bead": bead_id,
        "title": bead.get("title", ""),
        "kind": bead.get("issue_type", ""),
        "run": run,
        "neighbour": neighbour or "",
        "predicted_files": sorted(predict or []),
        "expect_pass": bool(expect_pass),
        "before": {
            "sha": head(repo),
            "branch": current_branch(repo),
            "exit": code,
            "at": now(),
            "output": tail(output),
        },
    }
    if pin is not None:
        record["coordination"] = pin
    verify_record(repo, root, record)
    locks: dict[str, str] = {}
    if lock_tests(repo, run, locks):
        record["locks"] = locks
    folder.mkdir(parents=True, exist_ok=True)
    save_record(root, record)
    print(f"opened {folder.relative_to(repo)} (before: exit {code})")
    return 0


def cmd_open(args: argparse.Namespace, repo: Path, root: Path) -> int:
    return open_record(repo, root, args.bead, args.run, args.neighbour, args.predict, args.expect_pass)


# ---------------------------------------------------------------- close


def refresh_bead_export(repo: Path, root: Path) -> None:
    """keep the committed bd export current, so trace without bd (CI) sees the beads."""
    if not shutil.which("bd"):
        return
    export = root / "work" / "beads.jsonl"
    export.parent.mkdir(parents=True, exist_ok=True)
    out = subprocess.run(["bd", "export", "-o", str(export)], cwd=repo, capture_output=True, text=True, check=False)
    if out.returncode != 0:
        print(f"loom: bd export failed ({out.returncode}); {export.relative_to(repo)} may be stale")


def _txt_tail(path: Path) -> str:
    """The tail of an evidence/1 output file, or "" when the file was never written."""
    return tail(path.read_text(encoding="utf-8", errors="replace")) if path.is_file() else ""


def upgrade_record(record: dict, folder: Path) -> list[Path]:
    """Fold an evidence/1 record's before tails into the record as evidence/2,
    so a resumed old bead also ends with two files.

    before.txt becomes `before.output` and criterion-N-before.txt (N from 1) becomes criterion N's
    `before_output`, each cut to its last TAIL_LINES lines. The record is changed in place; the
    caller saves it and then deletes the returned .txt files. An evidence/2 record is left as is.

    Args:
        record: the loaded record.toml, changed in place.
        folder: the bead's evidence folder.

    Returns:
        list[Path]: every .txt file in the folder, all of which evidence/2 replaces; empty for evidence/2.
    """
    if record.get("schema") == SCHEMA:
        return []
    record["before"].setdefault("output", _txt_tail(folder / "before.txt"))
    for index, criterion in enumerate(record.get("criteria", []), start=1):
        criterion.setdefault("before_output", _txt_tail(folder / f"criterion-{index}-before.txt"))
    record["schema"] = SCHEMA
    return sorted(folder.glob("*.txt"))


def close_runs(record: dict) -> int:
    """How often `L close` ran on this record: `[close] runs`, 0 when the table is missing."""
    runs = record.get("close", {}).get("runs", 0)
    return runs if isinstance(runs, int) else 0


def blocking_verdicts(record: dict) -> int:
    """BLOCKING verdicts this bead ever got: `[[verdicts]]` plus the current `[verdict]`.

    The history is only appended to, so unlike `[close] runs` park plus claim never resets it.
    """
    history = [v for v in record.get("verdicts", []) if v.get("value") == "BLOCKING"]
    return len(history) + (record.get("verdict", {}).get("value") == "BLOCKING")


def blocking_cap(repo: Path, root: Path, record: dict, bead: str) -> tuple[bool, str]:
    """Whether the two-BLOCKING cap stops close or verdict, and the override that lifts it.

    Below MAX_BLOCKING nothing happens. At the cap only an active override covering the
    branch lets the bead through (a paths-only override never matches a None path, as in the
    claim gate); the allowance is printed, the refusal goes to stderr.

    Args:
        repo: the repository root.
        root: the loom root, where the overrides live.
        record: the loaded record.toml.
        bead: the bead id named in the messages.

    Returns:
        tuple[bool, str]: (refused, describe() of the allowing override or "").
    """
    if blocking_verdicts(record) < MAX_BLOCKING:
        return False, ""
    branch = current_branch(repo)
    entry = overrides.matching(root, None, branch)
    if entry:
        print(f"loom: {bead}: two BLOCKING verdicts, allowed by {entry.describe()}")
        return False, entry.describe()
    print(
        f"loom: {bead} has two BLOCKING verdicts; the owner decides: park it with --owner, "
        f"or the owner records an override for this branch (loom.py override --branch {branch} ...)",
        file=sys.stderr,
    )
    return True, ""


def refuse_extra_close(record: dict, bead: str) -> bool:
    """Print the one-line refusal when the record already used its MAX_CLOSE_RUNS.

    Args:
        record: the loaded record.toml.
        bead: the bead id named in the park command.

    Returns:
        bool: True when close must exit 2 before it runs anything.
    """
    runs = close_runs(record)
    if runs < MAX_CLOSE_RUNS:
        return False
    print(
        f"loom: {bead} was closed {runs} times, a third close is refused; park: /loom:loom-close park {bead} <reason>",
        file=sys.stderr,
    )
    return True


def override_lines(repo: Path, root: Path, record: dict) -> list[str]:
    """One line per active paths override that covers the file of a changed or vanished lock.

    An override never lifts a lock; these lines make that visible where close refuses.
    """
    files = sorted({key.rsplit("::", 1)[0] for key, _how in broken_locks(repo, record)})
    branch = current_branch(repo)
    return [
        f"override {entry.describe()} covers {path} but does not unlock locked tests; restore the test or park"
        for path in files
        for entry in overrides.path_overrides(root, path, branch)
    ]


def checkout_restores_locks(repo: Path, record: dict, path: str) -> bool:
    """Whether `git checkout <before.sha> -- <path>` puts back every lock of `path`, and only that.

    Claim locks the test functions the file held at `[before] sha`; `amend --why test-first`
    may lock functions added later, which a whole-file checkout would delete. Close names the
    byte-for-byte checkout only when it is safe; otherwise it keeps the per-function advice.

    Args:
        repo: the repository root.
        record: the loaded record.toml, with `[before] sha` and `[locks]`.
        path: the repo-relative test file holding a broken lock.

    Returns:
        bool: True when the checkout restores the locked state of the file.
    """
    sha = record.get("before", {}).get("sha", "")
    if not sha:  # `git show :<path>` would read the index, not the claimed state
        return False
    old = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo, capture_output=True, text=True, check=False)
    then = source_hashes(old.stdout) if old.returncode == 0 else {}
    locks = {
        key.rsplit("::", 1)[1]: digest
        for key, digest in record.get("locks", {}).items()
        if key.rsplit("::", 1)[0] == path
    }
    # strict: every lock must be exactly what the file held at before.sha. A lock missing
    # there (added by amend, or a file created after claim) would be deleted or not restored.
    return bool(locks) and all(then.get(name) == digest for name, digest in locks.items())


def refuse_unlocked_tests(repo: Path, root: Path, record: dict, bead: str) -> bool:
    """Print why close is refused by the test lock.

    Two kinds of refusal, reported together: a `test_` function in a file the acceptance or
    a criterion names has no lock (the first one is named, with the amend that locks it);
    a locked function changed or vanished, or a named `::test_` id has no lock. An active
    paths override covering a broken lock's file is named too: an override never lifts a lock.

    Args:
        repo: the repository root.
        root: the loom root, where the overrides live.
        record: the loaded record.toml.
        bead: the bead id named in the amend and park commands.

    Returns:
        bool: True when close must exit 2 before it runs anything.
    """
    unlocked = unlocked_functions(repo, record)
    problems = lock_problems(repo, record)
    if not unlocked and not problems:
        return False
    problems += override_lines(repo, root, record)
    lines = ["loom: close refused, the acceptance test is locked, so the builder cannot weaken it:"]
    if unlocked:
        key, command = unlocked[0]
        more = f" and {len(unlocked) - 1} more" if len(unlocked) > 1 else ""
        lines += [
            f"  test {key}{more} has no lock;",
            f"  lock it while it still fails: loom.py amend {bead} --run {shlex.quote(command)} --why test-first",
        ]
    if problems:
        lines += [f"  {problem}" for problem in problems]
        for path in sorted({key.rsplit("::", 1)[0] for key, _ in broken_locks(repo, record)}):
            sibling = str(Path(path).with_name(Path(path).stem + "_extra.py"))
            if checkout_restores_locks(repo, record, path):
                restore = f"restore {path} byte for byte: git checkout {record['before']['sha']} -- {shlex.quote(path)}"
            else:
                restore = f"restore the locked function(s) in {path} to their original source"
            lines.append(f"  {restore}; put additional cases in {sibling} and lock them with amend while they fail")
        lines.append(f"  restore the locked tests, or park: /loom:loom-close park {bead} <reason>")
    print("\n".join(lines), file=sys.stderr)
    return True


def cmd_close(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Rerun the acceptance, neighbour and criteria and record the after state.

    Refusals exit 2 and leave record.toml untouched and uncounted: two BLOCKING verdicts
    without a branch override (see `blocking_cap`; an allowing override lands in
    `[close] override`), a third run (two closes per bead), a changed, vanished or unlocked
    acceptance test and changed files outside the bead's paths without --off-scope. Every other run counts in
    `[close] runs`, mirrored in `[pace] closes`. A close ends a resume: `[resumed]` is dropped,
    so a later amend refuses again.

    `[after] actual_files`, `fingerprint` and `prediction_miss` cover only the files
    `scope.classify` attributes to the bead; unrelated dirty or untracked files go to
    `[after] outside_files`, unfingerprinted, and close names them in one printed line.
    """
    from .metrics import format_lines, format_pace, record_for_close, run_lines

    record = load_record(root, args.bead)
    verify_record(repo, root, record)
    capped, allowed_by = blocking_cap(repo, root, record, args.bead)
    if capped or refuse_extra_close(record, args.bead) or refuse_unlocked_tests(repo, root, record, args.bead):
        return 2
    measured = record_for_close(repo, root, args.bead)
    off = measured["pace"]["off_scope"]
    if isinstance(off, list) and off and not getattr(args, "off_scope", None):
        print(
            f"loom: {len(off)} changed file(s) outside the bead's paths: {', '.join(off)}\n"
            f'  revert them, or close with: loom.py close {args.bead} --off-scope "<reason>"',
            file=sys.stderr,
        )
        return 2
    if getattr(args, "off_scope", None):
        measured["pace"]["off_scope_reason"] = args.off_scope
    if args.ci and (args.exit is None or not args.sha):
        raise LoomError("--ci needs --sha <commit the pipeline ran on> and --exit <its result>")
    close: dict[str, object] = {"runs": close_runs(record) + 1}
    if allowed_by:
        close["override"] = allowed_by
    record["close"] = close
    measured["pace"]["closes"] = record["close"]["runs"]
    refresh_bead_export(repo, root)
    folder = record_path(root, args.bead).parent
    old_files = upgrade_record(record, folder)
    after: dict[str, object]
    if args.ci:
        after = {
            "source": "ci",
            "ci": args.ci,
            "sha": args.sha,
            "exit": args.exit,
            "at": now(),
            "output": f"external run {args.ci} on {args.sha}: exit {args.exit}\n",
        }
        code = args.exit
    else:
        code, output = run_shell(record["run"], repo)
        after = {"source": "local", "sha": head(repo), "exit": code, "at": now(), "output": tail(output)}
        if record.get("neighbour"):
            n_code, n_output = run_shell(record["neighbour"], repo)
            after["neighbour_exit"] = n_code
            after["neighbour_output"] = tail(n_output)
    for criterion in record.get("criteria", []):
        if not args.ci:
            c_code, c_output = run_shell(criterion["run"], repo)
            criterion["after_exit"] = c_code
            criterion["after_output"] = tail(c_output)
            if c_code != 0:
                code = code or c_code
                after["exit"] = after["exit"] or c_code
    found = classify(repo, root, record, store_item(root, args.bead).get("paths"))
    actual = found.attributed
    predicted = set(record.get("predicted_files", []))
    after["actual_files"] = actual
    after["prediction_miss"] = len(predicted.symmetric_difference(actual))
    after["fingerprint"] = fingerprint(repo, actual)
    after["outside_files"] = found.outside
    record["after"] = after
    record["lines"], record["pace"] = measured["lines"], measured["pace"]
    record.pop("park", None)
    record.pop("resumed", None)
    verify_record(repo, root, record)
    save_record(root, record)
    for path in old_files:
        path.unlink()
    lines = format_lines("lines", measured["lines"]), format_lines("run", run_lines(repo, root))
    print("\n".join([*lines, format_pace(measured["pace"])]))  # what the record stores
    if found.outside:
        print(
            f"{len(found.outside)} changed file(s) outside the bead left out of the record: {', '.join(found.outside)}"
        )
    ok = code == 0 and after.get("neighbour_exit", 0) == 0
    print(
        f"closed {folder.relative_to(repo)}: after exit {after['exit']}, "
        f"neighbour exit {after.get('neighbour_exit', '-')}, prediction miss {after['prediction_miss']}"
    )
    return 0 if ok else 1


# ---------------------------------------------------------------- amend, seal, park, verdict


def cmd_amend(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Append an acceptance criterion found mid-bead (a reviewer's objection, a measurement).

    With `--why test-first` the test functions of the files the criterion names are locked
    too, the bead's new failing tests among them; functions locked already keep their hash.

    A closed record refuses, unless claim resumed it after a park (its `[resumed]` table):
    then the old `[after]` is kept as `[previous_after]`, so the history of the
    earlier close stays readable while the record counts as open again and the next close
    reruns the acceptance, the neighbour and every criterion. `[close] runs` is not touched.
    Nothing is written when the new criterion is refused.
    """
    record = load_record(root, args.bead)
    verify_record(repo, root, record)
    if "after" in record and "resumed" not in record:
        raise LoomError("the record is closed; amend before close so the new criterion is rerun")
    code, output = run_shell(args.run, repo)
    if code == 0 and not args.expect_pass:
        raise LoomError(
            "the new criterion already passes, so it proves nothing; "
            "pass --expect-pass to keep it as a characterization"
        )
    if args.why == "test-first":
        locks = record.get("locks", {})
        if lock_tests(repo, args.run, locks):
            record["locks"] = locks
    if "after" in record:
        record["previous_after"] = record.pop("after")
    record.pop("resumed", None)
    criteria = record.setdefault("criteria", [])
    criteria.append(
        {"run": args.run, "why": args.why or "", "before_exit": code, "at": now(), "before_output": tail(output)}
    )
    verify_record(repo, root, record)
    save_record(root, record)
    print(f"amended {args.bead}: criterion {len(criteria)} (before: exit {code})")
    return 0


def judges_current_close(verdict: dict, after: dict) -> bool:
    """True when the verdict judged the close recorded in `after`.

    A verdict stores the `[after] at` of the close it judged as `after_at`. A legacy verdict
    without it judged the current close when it was written at or after that close.

    Args:
        verdict: the record's `[verdict]` table.
        after: the record's `[after]` table.

    Returns:
        bool: False for a verdict on an earlier close.
    """
    if "after_at" in verdict:
        return verdict["after_at"] == after.get("at")
    return str(verdict.get("at", "")) >= str(after.get("at", ""))


def seal_refusal(record: dict) -> str | None:
    """Why the verdict forbids a seal, or None.

    No verdict at all seals (chore beads get no verifier). A verdict on the current close
    seals unless it is BLOCKING; a verdict on an earlier close never seals this one.
    """
    verdict, after = record.get("verdict"), record["after"]
    if not verdict:
        return None
    if not judges_current_close(verdict, after):
        return "the last verdict judged an earlier close; run the verifier on this close first"
    if verdict.get("value") == "BLOCKING":
        return "verdict BLOCKING; fix and close again, or park"
    return None


def cmd_seal(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """After committing exactly what close saw, move after.sha to HEAD so `check` is not stale.

    Refused while the verdict forbids it (see `seal_refusal`).
    """
    record = load_record(root, args.bead)
    verify_record(repo, root, record)
    after = record.get("after")
    if not after:
        raise LoomError(f"{args.bead} is not closed: run `loom.py close {args.bead}` first")
    refusal = seal_refusal(record)
    if refusal:
        raise LoomError(refusal)
    current = fingerprint(repo, after.get("actual_files", []))
    if current != after.get("fingerprint", current):
        raise LoomError("files changed since close; run `loom.py close` again")
    after["sha"] = head(repo)
    after["sealed_at"] = now()
    save_record(root, record)
    print(f"sealed {args.bead} at {after['sha'][:10]}; commit the evidence folder now")
    return 0


def cmd_park(args: argparse.Namespace, repo: Path, root: Path) -> int:
    from .claims import release

    record = load_record(root, args.bead)
    if getattr(args, "owner", False):
        from .beads import mark_owner

        mark_owner(repo, root, args.bead)  # before [park]: a refused tracker write leaves nothing half-parked
    record["park"] = {"reason": args.reason, "at": now()}
    save_record(root, record)
    release(repo, root, args.bead)
    owner = " (label owner, status blocked)" if getattr(args, "owner", False) else ""
    print(f"parked {args.bead}{owner}: {args.reason}. Resume with /loom:loom-claim {args.bead}")
    return 0


def cmd_verdict(args: argparse.Namespace, repo: Path, root: Path) -> int:
    """Store the verifier's report for the current close.

    Two BLOCKING verdicts without a branch override refuse with exit 2 (see `blocking_cap`).
    One verdict per close: a second verdict on the close an existing verdict judged exits 2
    and writes nothing. A verdict on a later close moves the old `[verdict]` to the end of
    `[[verdicts]]`, a history that is only appended to; verdict.md is overwritten (git keeps
    its history). The new `[verdict]` stores `after_at`, the `[after] at` of the close it judges.
    """
    record = load_record(root, args.bead)
    verify_record(repo, root, record)
    if "after" not in record:
        raise LoomError("close the evidence before a verdict: the verifier judges the after state")
    if blocking_cap(repo, root, record, args.bead)[0]:
        return 2
    existing = record.get("verdict")
    if existing and judges_current_close(existing, record["after"]):
        print(
            f"loom verdict: {args.bead} already has verdict {existing.get('value')}; "
            "one verifier round per close; the owner decides a second",
            file=sys.stderr,
        )
        return 2
    report = Path(args.report)
    folder = record_path(root, args.bead).parent
    (folder / "verdict.md").write_text(report.read_text(encoding="utf-8"), encoding="utf-8")
    if existing:
        record.setdefault("verdicts", []).append(existing)
    record["verdict"] = {"value": args.value, "sha": head(repo), "at": now(), "after_at": record["after"]["at"]}
    save_record(root, record)
    print(f"verdict {args.value} recorded for {args.bead}")
    return 0


# ---------------------------------------------------------------- check (CI gate, contract unchanged)


def problems_of(record: dict, repo: Path, root: Path, require_verdict: bool) -> list[str]:
    found: list[str] = []
    before, after = record.get("before", {}), record.get("after")
    if record.get("schema") not in READABLE_SCHEMAS:
        found.append(f"schema is {record.get('schema')!r}, expected one of {READABLE_SCHEMAS!r}")
    if not record.get("expect_pass") and before.get("exit") == 0:
        found.append("before passed: the acceptance command did not fail before the change")
    if after is None:
        found.append("not closed: run `loom.py close`")
        return found
    if after.get("exit") != 0:
        found.append(f"after failed (exit {after.get('exit')})")
    if after.get("neighbour_exit", 0) != 0:
        found.append(f"neighbour failed (exit {after.get('neighbour_exit')})")
    folder = record_path(root, record["bead"]).parent.relative_to(repo).as_posix() + "/"
    later = sh(["git", "diff", "--name-only", after["sha"]], repo, check=False).splitlines()
    generated = generated_outside(repo, root, record)  # outside the fingerprint, so not stale either
    stale = [p for p in later if p and not p.startswith(folder) and not generated(p)]
    if stale:
        found.append(f"stale: {len(stale)} file(s) changed after close, e.g. {stale[0]}; close again")
    if require_verdict:
        verdict = record.get("verdict", {})
        value = verdict.get("value")
        if verdict and not judges_current_close(verdict, after):
            found.append("verdict judged an earlier close; PASS on this close required")
        elif value != "PASS":
            found.append(f"verdict is {value or 'missing'}, PASS required")
    return found


def cmd_check(args: argparse.Namespace, repo: Path, root: Path) -> int:
    binding(repo, root)
    store_items(root)  # a conflicted store fails here, before any lookup can swallow it
    bead = args.bead
    if not bead:
        branch = os.environ.get("CI_COMMIT_REF_NAME") or os.environ.get("GITHUB_HEAD_REF")
        branch = branch or sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo)
        bead = bead_from_branch(repo, root, branch)
        if not bead:
            print(f"loom check: branch {branch!r} names no known bead; nothing to check")
            return 0
    base = args.base or default_base(repo)
    touched = sh(["git", "diff", "--name-only", f"{base}...HEAD"], repo).splitlines()
    paths = [p.strip() for p in args.paths.split(",") if p.strip()]
    if not any(f.startswith(tuple(paths)) for f in touched):
        print(f"loom check: {bead} touches none of {paths}; no evidence required")
        return 0
    types = {t.strip() for t in args.types.split(",") if t.strip()}
    if not record_path(root, bead).is_file():
        kind = ""
        try:
            kind = read_bead(repo, bead, root).get("issue_type", "")
        except LoomError:
            pass
        if kind and kind not in types:
            print(f"loom check: {bead} is a {kind}; evidence required only for {sorted(types)}")
            return 0
        print(f"loom check FAILED: {bead} changes {paths} but has no {record_path(root, bead).relative_to(repo)}")
        return 1
    record = load_record(root, bead)
    verify_record(repo, root, record)
    found = problems_of(record, repo, root, args.require_verdict)
    for problem in found:
        print(f"loom check FAILED: {bead}: {problem}")
    if not found:
        print(f"loom check: {bead} evidence ok")
    return 1 if found else 0
