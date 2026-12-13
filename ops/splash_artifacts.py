#!/usr/bin/env python3
"""Stage/verify an explicit immutable Splash asset lock; never install or start services."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

_HEX = re.compile(r"[0-9a-f]{64}")
_REV = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*")


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_lock(path: Path) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate lock key")
            result[key] = value
        return result

    doc = json.loads(path.read_text(), object_pairs_hook=unique)
    if not isinstance(doc, dict) or type(doc.get("schema_version")) is not int or doc["schema_version"] != 1:
        raise ValueError("unsupported artifact lock")
    models = doc.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError("missing artifact inventory")
    repos: set[str] = set()
    for model in models:
        if not isinstance(model, dict):
            raise ValueError("invalid model lock")
        repo, rev, files = model.get("repository"), model.get("revision"), model.get("files")
        if (
            not isinstance(repo, str) or not _REPO.fullmatch(repo)
            or ".." in repo or repo in repos
            or not isinstance(rev, str) or not _REV.fullmatch(rev)
            or not isinstance(files, list) or not files
        ):
            raise ValueError("invalid immutable model identity")
        repos.add(repo)
        names: set[str] = set()
        for entry in files:
            if not isinstance(entry, dict) or set(entry) != {"path", "bytes", "sha256"}:
                raise ValueError("invalid artifact fields")
            name, size, sha = entry["path"], entry["bytes"], entry["sha256"]
            if (
                not isinstance(name, str) or not name
                or not re.fullmatch(r"[A-Za-z0-9_./-]+", name)
                or any(p in ("", ".", "..") for p in name.split("/"))
                or name in names
                or type(size) is not int or size <= 0
                or not isinstance(sha, str) or not _HEX.fullmatch(sha)
            ):
                raise ValueError("invalid artifact identity")
            names.add(name)
    return doc


def source_bytes(lock: dict[str, Any]) -> int:
    return sum(int(entry["bytes"]) for model in lock["models"] for entry in model["files"])


def _path(root: Path, repo: str, name: str) -> Path:
    path = root / repo / name
    # Reject symlinked ancestors too; the staged tree must remain independently movable.
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("artifact path contains a link")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("artifact escaped staging root")
    return path


def _check(path: Path, entry: dict[str, Any]) -> None:
    if not path.is_file() or path.stat().st_size != entry["bytes"]:
        raise ValueError("artifact size or presence mismatch")
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            sha.update(block)
    if sha.hexdigest() != entry["sha256"]:
        raise ValueError("artifact digest mismatch")


def verify(lock: dict[str, Any], root: Path) -> dict[str, Any]:
    models = []
    for model in lock["models"]:
        for entry in model["files"]:
            _check(_path(root, model["repository"], entry["path"]), entry)
        models.append({
            "repository": model["repository"], "revision": model["revision"],
            "manifest_sha256": digest(model), "files": len(model["files"]),
        })
    return {"lock_sha256": digest(lock), "verified_bytes": source_bytes(lock), "models": models}


def download(lock: dict[str, Any], root: Path, *, reserve_bytes: int) -> dict[str, Any]:
    """Resume only verified whole files; a partial download never becomes an asset."""
    if reserve_bytes < 0:
        raise ValueError("negative disk reserve")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    missing = 0
    for model in lock["models"]:
        for entry in model["files"]:
            path = _path(root, model["repository"], entry["path"])
            if path.exists():
                _check(path, entry)
            else:
                missing += entry["bytes"]
    if shutil.disk_usage(root).free < missing + reserve_bytes:
        raise ValueError("insufficient disk for locked sources and declared preparation/rollback reserve")
    for model in lock["models"]:
        for entry in model["files"]:
            path = _path(root, model["repository"], entry["path"])
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            url = (
                "https://huggingface.co/" + model["repository"] + "/resolve/"
                + model["revision"] + "/" + entry["path"]
            )
            fd, temporary = tempfile.mkstemp(prefix=".download-", dir=path.parent)
            partial = Path(temporary)
            try:
                with os.fdopen(fd, "wb") as dest, urllib.request.urlopen(url, timeout=60) as source:
                    count = 0
                    while block := source.read(8 * 1024 * 1024):
                        count += len(block)
                        if count > entry["bytes"]:
                            raise ValueError("download exceeds locked size")
                        dest.write(block)
                    dest.flush()
                    os.fsync(dest.fileno())
                _check(partial, entry)
                # Do not overwrite a concurrent staging operation.
                os.link(partial, path)
            finally:
                partial.unlink(missing_ok=True)
    return verify(lock, root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "verify", "download"))
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--reserve-gib", type=int)
    args = parser.parse_args()
    try:
        lock = load_lock(args.lock)
        if args.action == "inventory":
            result = {"lock_sha256": digest(lock), "source_bytes": source_bytes(lock)}
        else:
            if args.root is None:
                parser.error("--root is required")
            if args.action == "download":
                if args.reserve_gib is None or args.reserve_gib < 0:
                    parser.error("--reserve-gib must explicitly cover preparation, temporary and rollback space")
                result = download(lock, args.root, reserve_bytes=args.reserve_gib * 1024**3)
            else:
                result = verify(lock, args.root)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError):
        # Redirects can carry signed URLs; do not print exceptions or private filesystem paths.
        print("Artifact operation failed; verify lock, files, disk reserve and network access.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
