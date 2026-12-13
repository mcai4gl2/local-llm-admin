#!/usr/bin/env python3
"""Stage a pinned Ollama MLX manifest in an isolated model store; never start a service."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_HEX = re.compile(r"[0-9a-f]{64}")
_MODEL = re.compile(r"[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*")


def _json(raw: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def load_source(lock_path: Path, manifest_path: Path) -> dict[str, Any]:
    if manifest_path.stat().st_size > 2 * 1024**2 or lock_path.stat().st_size > 2 * 1024**2:
        raise ValueError("metadata too large")
    lock = _json(lock_path.read_bytes())
    candidate = lock.get("ollama")
    if type(lock.get("schema_version")) is not int or lock["schema_version"] != 1 or not isinstance(candidate, dict):
        raise ValueError("invalid candidate lock")
    model, sha = candidate.get("model"), candidate.get("manifest_sha256")
    if not isinstance(model, str) or not _MODEL.fullmatch(model) or ".." in model:
        raise ValueError("invalid model tag")
    if not isinstance(sha, str) or not _HEX.fullmatch(sha):
        raise ValueError("invalid manifest digest")
    name, tag = model.split(":")
    origin = "https://registry.ollama.ai/v2/library/" + name
    if candidate.get("manifest_url") != origin + "/manifests/sha256:" + sha:
        raise ValueError("unexpected immutable manifest origin")
    raw = manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("manifest digest mismatch")
    manifest = _json(raw)
    if (manifest.get("schemaVersion") != 2 or manifest.get("runner") != "mlx"
            or manifest.get("format") != "safetensors"
            or manifest.get("mediaType") != "application/vnd.docker.distribution.manifest.v2+json"):
        raise ValueError("unsupported pinned MLX manifest")
    layers = manifest.get("layers")
    if not isinstance(layers, list) or not layers or len(layers) > 10000:
        raise ValueError("invalid layer inventory")
    blobs: dict[str, int] = {}
    for entry in [manifest.get("config"), *layers]:
        if not isinstance(entry, dict):
            raise ValueError("invalid blob entry")
        digest, size = entry.get("digest"), entry.get("size")
        if (not isinstance(digest, str) or not digest.startswith("sha256:")
                or not _HEX.fullmatch(digest[7:]) or type(size) is not int or size <= 0):
            raise ValueError("invalid blob identity")
        if digest in blobs and blobs[digest] != size:
            raise ValueError("conflicting duplicate blob size")
        blobs[digest] = size
    return {"model": model, "name": name, "tag": tag, "origin": origin,
            "manifest_sha256": sha, "raw_manifest": raw, "blobs": blobs}


def _safe(path: Path) -> None:
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("staging path contains a symlink")


def _blob(root: Path, digest: str) -> Path:
    path = root / "blobs" / digest.replace(":", "-")
    _safe(path)
    return path


def _check(path: Path, digest: str, size: int) -> None:
    _safe(path)
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("blob size or presence mismatch")
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024**2), b""):
            sha.update(block)
    if sha.hexdigest() != digest[7:]:
        raise ValueError("blob digest mismatch")


def _manifest_path(source: dict[str, Any], root: Path) -> Path:
    name: str = source["name"]
    tag: str = source["tag"]
    path = root / "manifests/registry.ollama.ai/library" / name / tag
    _safe(path)
    return path


def verify(source: dict[str, Any], root: Path, *, require_published: bool = True) -> dict[str, Any]:
    manifest = _manifest_path(source, root)
    if manifest.exists():
        if manifest.read_bytes() != source["raw_manifest"]:
            raise ValueError("published manifest differs")
    elif require_published:
        raise ValueError("published manifest is missing")
    for digest, size in source["blobs"].items():
        _check(_blob(root, digest), digest, size)
    return {"model": source["model"], "manifest_sha256": source["manifest_sha256"],
            "verified_blobs": len(source["blobs"]), "verified_bytes": sum(source["blobs"].values()),
            "runtime_executed": False}


def _publish(source: dict[str, Any], root: Path) -> None:
    path = _manifest_path(source, root)
    if path.exists():
        if path.read_bytes() != source["raw_manifest"]:
            raise ValueError("existing model tag differs")
        return
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=".manifest-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(source["raw_manifest"])
            f.flush()
            os.fsync(f.fileno())
        _safe(path)
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _retry_delay(error: Exception, attempt: int) -> float | None:
    """Bound retries to transient transport/status failures; never retry bad digests."""
    if attempt >= 2:
        return None
    delay = float(2**attempt)
    if isinstance(error, urllib.error.HTTPError):
        if error.code not in (429, 500, 502, 503, 504):
            return None
        value = error.headers.get("Retry-After", "") if error.headers else ""
        if value.isdecimal():
            if float(value) > 60:
                return None  # Leave a longer server backoff to a later invocation.
            delay = max(delay, float(value))
        return delay
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, (TimeoutError, ConnectionError, http.client.IncompleteRead)):
        return delay
    return None


def download(source: dict[str, Any], root: Path, *, reserve_bytes: int, workers: int) -> dict[str, Any]:
    if type(reserve_bytes) is not int or reserve_bytes < 0 or type(workers) is not int or not 1 <= workers <= 32:
        raise ValueError("explicit nonnegative disk reserve and one to 32 workers required")
    _safe(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    pending = []
    for digest, size in source["blobs"].items():
        path = _blob(root, digest)
        if path.exists():
            _check(path, digest, size)
        else:
            pending.append((digest, size))
    if shutil.disk_usage(root).free < sum(size for _, size in pending) + reserve_bytes:
        raise ValueError("insufficient disk for locked blobs and declared reserve")
    (root / "blobs").mkdir(exist_ok=True, mode=0o700)
    failed = threading.Event()
    failure_lock = threading.Lock()
    first_failure: list[str] = []

    def stage(entry: tuple[str, int]) -> None:
        if failed.is_set():
            raise ValueError("another blob failed; remaining transfers stopped")
        digest, size = entry
        path = _blob(root, digest)
        fd, name = tempfile.mkstemp(prefix=".download-", dir=path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(fd, "w+b") as output:
                for attempt in range(3):
                    if failed.is_set():
                        raise ValueError("another blob failed; retries stopped")
                    try:
                        output.seek(0)
                        output.truncate()
                        with urllib.request.urlopen(
                            source["origin"] + "/blobs/" + digest, timeout=60,
                        ) as response:
                            count = 0
                            for block in iter(lambda: response.read(8 * 1024**2), b""):
                                count += len(block)
                                if count > size:
                                    raise ValueError("blob exceeds locked size")
                                output.write(block)
                        if count < size:
                            raise http.client.IncompleteRead(b"", size - count)
                        output.flush()
                        os.fsync(output.fileno())
                        _check(temporary, digest, size)
                        _safe(path)
                        os.link(temporary, path)
                        break
                    except Exception as error:
                        delay = _retry_delay(error, attempt)
                        if isinstance(error, urllib.error.HTTPError):
                            error.close()
                        if delay is None or failed.is_set():
                            raise
                        time.sleep(delay)
        except Exception as error:
            with failure_lock:
                if not first_failure:
                    kind = type(error).__name__
                    if isinstance(error, urllib.error.HTTPError):
                        kind += ":" + str(error.code)
                    elif isinstance(error, ValueError) and str(error) in (
                        "blob exceeds locked size", "blob size or presence mismatch", "blob digest mismatch",
                    ):
                        kind += ":" + str(error)
                    first_failure.append(f"{kind}, {digest}")
                failed.set()
            raise
        finally:
            temporary.unlink(missing_ok=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(stage, entry) for entry in pending]
        try:
            for future in concurrent.futures.as_completed(futures):
                future.result()
        except Exception:
            failed.set()
            for future in futures:
                future.cancel()
            # Surface the draining state promptly without signed URLs or server text.
            with failure_lock:
                detail = first_failure[0] if first_failure else "worker failure"
            print(f"Blob staging stopped ({detail}); letting active transfers finish.", file=sys.stderr, flush=True)
            raise ValueError("blob staging failed; verified whole blobs are retained") from None
    receipt = verify(source, root, require_published=False)
    _publish(source, root)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "download", "verify"))
    parser.add_argument("--candidate-lock", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--reserve-gib", type=int)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    try:
        source = load_source(args.candidate_lock, args.manifest)
        if args.action == "inventory":
            result = {"model": source["model"], "manifest_sha256": source["manifest_sha256"],
                      "unique_blobs": len(source["blobs"]), "unique_bytes": sum(source["blobs"].values())}
        else:
            if args.root is None:
                parser.error("--root must name the isolated staging model store")
            if args.action == "download":
                if args.reserve_gib is None or args.reserve_gib < 0:
                    parser.error("--reserve-gib must explicitly cover temporary, preparation and rollback space")
                result = download(source, args.root, reserve_bytes=args.reserve_gib * 1024**3, workers=args.workers)
            else:
                result = verify(source, args.root)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError):
        # Redirects can contain signed URLs; never print an exception or credentials.
        print("Ollama artifact operation failed; check pinned metadata, files, disk reserve and network.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
