#!/usr/bin/env python3
"""Apply an audited context-admission overlay to a stopped Splash 1.8.0 tree."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

UPSTREAM_SHA256 = "bc8427105ff4f368a6f9a75c08665278f4502bdcd4051f4201b8e9fd2d324293"
PATCHED_SHA256 = "793a86a045115b98cf0d0897e9c61f5a190131f2c3eba475c8a23250facb05e3"
OLD = b"        return min(max_new, remaining)\n"
NEW = b"""        if max_new > remaining:
            raise APIError(
                400,
                f"input plus requested output exceeds context: "
                f"{len(prompt_tokens)} + {max_new} > {self.max_context}",
                "context_length_exceeded",
            )
        return max_new
"""


def patch_source(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != UPSTREAM_SHA256 or source.count(OLD) != 1:
        raise ValueError("Unaudited Splash frontend source")
    patched = source.replace(OLD, NEW)
    if hashlib.sha256(patched).hexdigest() != PATCHED_SHA256:
        raise ValueError("Context overlay digest mismatch")
    compile(patched, "frontend.py", "exec")
    return patched


def install(runtime: Path, *, apply: bool = False) -> dict[str, str]:
    """Caller must independently prove absence of runtime processes before applying."""
    path = runtime / "server/frontend.py"
    backup = path.with_suffix(".py.upstream")
    for target in (path, backup):
        if any(p.is_symlink() for p in (target, *target.parents)):
            raise ValueError("Context overlay target contains a symlink")
    if (runtime.parent / "run/splash.json").exists():
        raise ValueError("Stop and clear verified ownership before applying overlay")
    cache = path.parent / "__pycache__"
    if cache.is_symlink():
        raise ValueError("Context overlay bytecode directory contains a symlink")
    bytecode = list(cache.glob("frontend.*.pyc")) if cache.exists() else []
    if any(p.is_symlink() or not p.is_file() for p in bytecode):
        raise ValueError("Context overlay bytecode is not a regular file")
    source = path.read_bytes()
    current = hashlib.sha256(source).hexdigest()
    if backup.exists() and hashlib.sha256(backup.read_bytes()).hexdigest() != UPSTREAM_SHA256:
        raise ValueError("Context overlay backup differs from upstream")
    if current == PATCHED_SHA256:
        if not backup.is_file():
            raise ValueError("Context overlay backup missing")
        if apply:
            for cached in bytecode:
                cached.unlink()
        return {"state": "already_applied", "sha256": PATCHED_SHA256}
    patched = patch_source(source)
    if not apply:
        return {"state": "reviewed", "sha256": PATCHED_SHA256}
    if not backup.exists():
        with backup.open("xb") as handle:
            handle.write(source)
            handle.flush()
            os.fsync(handle.fileno())
    fd, name = tempfile.mkstemp(prefix="frontend-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(patched)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(name, path.stat().st_mode & 0o777)
        os.replace(name, path)
        # Release archives include unchecked-hash pycs: changed .py alone is insufficient.
        for cached in bytecode:
            cached.unlink()
    finally:
        Path(name).unlink(missing_ok=True)
    return {"state": "applied", "sha256": PATCHED_SHA256}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(install(args.runtime, apply=args.apply), sort_keys=True))


if __name__ == "__main__":
    main()
