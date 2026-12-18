"""Opt-in, commit-pinned coordination documents; evidence and claims remain local."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path

from .common import LoomError
from .config import repo_config

MANIFEST = "coordination.json"
FOLDERS = ("decisions", "requirements", "lessons")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def configuration(repo: Path) -> dict[str, str] | None:
    return _stanza(repo_config(repo).get("coordination"))


def _stanza(raw: object) -> dict[str, str] | None:
    if raw is None:
        return None
    if (
        not isinstance(raw, dict)
        or set(raw) != {"repository", "project"}
        or not isinstance(raw["repository"], str)
        or not raw["repository"].strip()
        or not isinstance(raw["project"], str)
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", raw["project"])
    ):
        raise LoomError("coordination requires repository and a safe project identifier")
    return raw


def managed_path(rel: str) -> bool:
    parts = rel.split("/")
    return rel in ("BRIEF.md", MANIFEST) or (
        len(parts) == 2 and parts[0] in FOLDERS and bool(re.fullmatch(r"[\w.-]+\.md", parts[1]))
    )


def read_only(rel: str) -> bool:
    """managed_path with case ignored: on a case-insensitive disk `brief.md` is `BRIEF.md`."""
    parts = rel.casefold().split("/")
    return parts in (["brief.md"], [MANIFEST]) or (
        len(parts) == 2 and parts[0] in FOLDERS and bool(re.fullmatch(r"[\w.-]+\.md", parts[1]))
    )


def _git(checkout: Path, *args: str) -> bytes:
    # Replacement refs would let a local checkout show other bytes behind the pinned commit ID.
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=checkout, capture_output=True, check=False)
    if result.returncode:
        raise LoomError(f"coordination git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def _source(repo: Path, checkout: Path, cfg: dict[str, str], revision: str) -> dict[str, bytes]:
    checkout = checkout.resolve()
    if not checkout.is_dir() or checkout == repo.resolve():
        raise LoomError("coordination checkout must be a separate Git repository")
    if Path(_git(checkout, "rev-parse", "--show-toplevel").decode().strip()).resolve() != checkout:
        raise LoomError("coordination checkout must be the repository root")
    if _git(checkout, "remote", "get-url", "origin").decode().strip() != cfg["repository"]:
        raise LoomError("coordination checkout origin does not match configured repository")
    if (
        not SHA.fullmatch(revision)
        or _git(checkout, "rev-parse", "--verify", revision + "^{commit}").decode().strip() != revision
    ):
        raise LoomError("coordination revision must be a full commit SHA")
    prefix = f"projects/{cfg['project']}/"
    docs = {}
    for entry in _git(checkout, "ls-tree", "-r", "-z", revision, "--", prefix).split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        rel = path.decode().removeprefix(prefix)
        if rel == MANIFEST or not managed_path(rel):
            raise LoomError(f"unsupported coordination document: {rel}")
        if mode != "100644" or kind != "blob":
            raise LoomError(f"coordination document must be a regular non-executable file: {rel}")
        docs[rel] = _git(checkout, "cat-file", "blob", oid)
        try:
            docs[rel].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LoomError(f"coordination document must be UTF-8: {rel}") from exc
    if "BRIEF.md" not in docs:
        raise LoomError(f"coordination source has no {prefix}BRIEF.md")
    return docs


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(cfg: dict[str, str], revision: str, docs: dict[str, bytes]) -> dict:
    return {"schema": 1, **cfg, "commit": revision, "files": {p: _hash(b) for p, b in sorted(docs.items())}}


def _encode(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def _safe_root(repo: Path, root: Path) -> None:
    if root.is_symlink() or root.resolve() == repo.resolve() or not root.resolve().is_relative_to(repo.resolve()):
        raise LoomError("coordination snapshot must be inside the product repository")


def _local_docs(repo: Path, root: Path) -> dict[str, bytes]:
    _safe_root(repo, root)
    paths = [root / "BRIEF.md"]
    for name in FOLDERS:
        folder = root / name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise LoomError(f"unsafe snapshot directory: {folder}")
        if folder.is_dir():
            paths.extend(folder.glob("*.md"))
    docs = {}
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise LoomError(f"unsafe snapshot document: {path}")
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            if not managed_path(rel):
                raise LoomError(f"unsupported snapshot document: {rel}")
            if path.stat().st_mode & 0o111:
                raise LoomError(f"snapshot document must be a regular non-executable file: {rel}")
            docs[rel] = path.read_bytes()
    return docs


def _read_manifest(repo: Path, root: Path, cfg: dict[str, str]) -> dict:
    docs = _local_docs(repo, root)
    path = root / MANIFEST
    if path.is_symlink() or not path.is_file():
        raise LoomError("coordination snapshot missing; run coordination sync")
    return _check_manifest(path.read_bytes(), cfg, docs)


def _check_manifest(raw: bytes, cfg: dict[str, str], docs: dict[str, bytes]) -> dict:
    try:
        value = json.loads(raw)
        if (
            not isinstance(value, dict)
            or set(value) != {"schema", "repository", "project", "commit", "files"}
            or value["schema"] != 1
            or any(value[k] != v for k, v in cfg.items())
            or not isinstance(value["commit"], str)
            or not SHA.fullmatch(value["commit"])
            or "BRIEF.md" not in docs
            or value["files"] != {p: _hash(b) for p, b in docs.items()}
        ):
            raise ValueError("snapshot content, configuration or hashes do not match")
    except (ValueError, UnicodeError) as exc:
        raise LoomError(f"invalid coordination snapshot: {exc}") from exc
    return value


def _stray(root: Path) -> bool:
    return (root / MANIFEST).exists() or (root / MANIFEST).is_symlink()


def binding(repo: Path, root: Path) -> dict[str, str] | None:
    cfg = configuration(repo)
    if cfg is None:
        return None  # not opted in: a stray manifest changes nothing; status and verify report it
    value = _read_manifest(repo, root, cfg)
    return {**cfg, "commit": value["commit"], "snapshot_sha256": _hash(_encode(value))}


def _blob(repo: Path, spec: str) -> bytes | None:
    result = subprocess.run(
        ["git", "--no-replace-objects", "show", spec], cwd=repo, capture_output=True, check=False
    )
    return result.stdout if result.returncode == 0 else None


def _stanza_in_git(repo: Path, tree: str) -> object:
    """The raw coordination stanza as repo_config would read it from HEAD ("HEAD") or the index ("")."""
    try:
        pyproject = _blob(repo, f"{tree}:pyproject.toml")
        if pyproject is not None:
            section = tomllib.loads(pyproject.decode()).get("tool", {}).get("loom")
            if section:
                return section.get("coordination")
        dotfile = _blob(repo, f"{tree}:.loom.toml")
        if dotfile is None:
            return None
        data = tomllib.loads(dotfile.decode())
        return data.get("tool", {}).get("loom", data).get("coordination")
    except (ValueError, UnicodeError) as exc:
        raise LoomError(f"unreadable loom configuration in {tree or 'the index'}: {exc}") from exc


def _indexed(repo: Path, prefix: str) -> dict[str, tuple[str, str, str]]:
    """Index entries under the loom root that coordination would manage: rel -> (mode, oid, stage)."""
    found = {}
    for entry in _git(repo, "ls-files", "-s", "-z", "--", prefix).split(b"\0"):
        if not entry:
            continue
        meta, path = entry.decode().split("\t", 1)
        rel = path.removeprefix(prefix)
        if read_only(rel):
            mode, oid, stage = meta.split()
            found[rel] = (mode, oid, stage)
    return found


def _snapshot_changes(repo: Path, prefix: str) -> bool:
    """True when a managed path differs between HEAD, index and worktree, untracked files included."""
    status = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", prefix)
    paths = [t[3:] if len(t) > 3 and t[2] == " " else t for t in status.decode().split("\0") if t]
    return any(read_only(p.removeprefix(prefix)) for p in paths if p.startswith(prefix))


def verify_index(repo: Path, root: Path, worktree: bool = False) -> None:
    """Refuse a commit that would record an incomplete or inconsistent coordination snapshot.

    A plain commit records the index, so the index alone must hold a complete snapshot with its
    configuration. A commit that also takes worktree content (-a, pathspecs, or staging in the same
    command) cannot be predicted here, so it may not change the snapshot at all.
    """
    prefix = root.relative_to(repo).as_posix() + "/"
    entries = _indexed(repo, prefix)
    indexed_raw = _stanza_in_git(repo, "")
    worktree_raw = repo_config(repo).get("coordination")
    if indexed_raw is None and worktree_raw is None and MANIFEST not in entries:
        return
    if worktree and (
        _snapshot_changes(repo, prefix) or not indexed_raw == worktree_raw == _stanza_in_git(repo, "HEAD")
    ):
        raise LoomError(
            "coordination snapshot changes must be committed on their own: "
            "stage the documents, manifest and configuration, then run a plain `git commit`"
        )
    cfg = _stanza(indexed_raw)
    if cfg is None:
        if MANIFEST in entries:
            raise LoomError("coordination manifest is staged without its configuration; stage the coordination stanza")
        return
    docs = {}
    for rel, (mode, oid, stage) in entries.items():
        if stage != "0":
            raise LoomError(f"coordination document has unresolved merge conflicts: {rel}")
        if not managed_path(rel):
            raise LoomError(f"unsupported coordination document in the index: {rel}")
        if mode != "100644":
            raise LoomError(f"coordination document must be a regular non-executable file: {rel}")
        if rel != MANIFEST:
            docs[rel] = _git(repo, "cat-file", "blob", oid)
    if MANIFEST not in entries:
        raise LoomError("coordination snapshot is not fully staged; stage all managed documents and the manifest")
    _check_manifest(_git(repo, "cat-file", "blob", entries[MANIFEST][1]), cfg, docs)


def verify_record(repo: Path, root: Path, record: dict) -> None:
    if record.get("coordination") != binding(repo, root):
        raise LoomError("coordination pin differs from evidence/claim; use its original snapshot")


def verify_snapshot(repo: Path, root: Path, checkout: Path | None = None) -> dict[str, str]:
    result = binding(repo, root)
    if result is None:
        stray = f"; {root / MANIFEST} is ignored until it is" if _stray(root) else ""
        raise LoomError(f"coordination is not configured{stray}")
    if checkout is not None:
        cfg = {"repository": result["repository"], "project": result["project"]}
        expected = _manifest(cfg, result["commit"], _source(repo, checkout, cfg, result["commit"]))
        if _hash(_encode(expected)) != result["snapshot_sha256"]:
            raise LoomError("coordination snapshot differs from committed source")
    return result


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(data)
    try:
        temp.chmod(0o644)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _interrupted(manifest: Path, cfg: dict[str, str], local: dict[str, bytes], docs: dict[str, bytes]) -> bool:
    """True when every local document is either in the old manifest or the new source.

    That is what an interrupted sync towards these documents leaves behind, so running the
    same sync again may finish it. Any other change is drift and stays refused.
    """
    if manifest.is_symlink():
        return False
    try:
        old = json.loads(manifest.read_bytes())
        files = old["files"]
        if any(old[k] != v for k, v in cfg.items()) or not isinstance(files, dict):
            return False
    except (ValueError, UnicodeError, KeyError, TypeError):
        return False
    return all(_hash(b) == files.get(p) or b == docs.get(p) for p, b in local.items())


def sync_snapshot(repo: Path, root: Path, checkout: Path, revision: str) -> dict[str, str]:
    cfg = configuration(repo)
    if cfg is None:
        raise LoomError("coordination is not configured")
    local = _local_docs(repo, root)
    docs = _source(repo, checkout, cfg, revision)
    value = _manifest(cfg, revision, docs)
    manifest = root / MANIFEST
    if manifest.exists() or manifest.is_symlink():
        try:
            previous = _read_manifest(repo, root, cfg)
        except LoomError:
            if not _interrupted(manifest, cfg, local, docs):
                raise
        else:
            if previous == value:
                return verify_snapshot(repo, root)
    elif any(docs.get(p) != b for p, b in local.items()):
        raise LoomError("coordination migration refused: reconcile existing documents in the source repository first")
    if any((root / ".state/claims").glob("*.toml")):
        raise LoomError("coordination cannot change snapshot while a local claim exists; release it first")
    for rel, contents in docs.items():
        if local.get(rel) != contents:
            _write(root / rel, contents)
    for rel in local.keys() - docs.keys():
        (root / rel).unlink()
    _write(manifest, _encode(value))  # last: interrupted updates fail verification
    return verify_snapshot(repo, root)


def cmd_coordination(args: argparse.Namespace, repo: Path, root: Path) -> int:
    if args.action == "sync":
        result = sync_snapshot(repo, root, Path(args.checkout), args.revision)
    elif args.action == "verify":
        result = verify_snapshot(repo, root, Path(args.checkout) if args.checkout else None)
    else:
        result = binding(repo, root)
    print(json.dumps(result or {"enabled": False, "ignored_manifest": _stray(root)}, sort_keys=True, indent=2))
    return 0
