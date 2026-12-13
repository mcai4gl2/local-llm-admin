"""OCI staging binds immutable metadata and every blob before publishing a model tag."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

SPEC = importlib.util.spec_from_file_location("ollama_artifacts", Path(__file__).parents[1] / "ops/ollama_artifacts.py")
assert SPEC and SPEC.loader
artifacts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(artifacts)


def source(tmp_path: Path) -> tuple[dict[str, Any], bytes, dict[str, bytes]]:
    bodies = [b'{"model_format":"safetensors"}', b"tensor bytes", b"tokenizer"]
    blobs = {"sha256:" + hashlib.sha256(body).hexdigest(): body for body in bodies}
    entries = [{"digest": digest, "size": len(body), "mediaType": "application/octet-stream"}
               for digest, body in blobs.items()]
    raw = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                      "runner": "mlx", "format": "safetensors", "config": entries[0],
                      "layers": [*entries[1:], entries[1]]}).encode()
    sha = hashlib.sha256(raw).hexdigest()
    lock = tmp_path / "candidates.json"
    lock.write_text(json.dumps({"schema_version": 1, "ollama": {
        "model": "example:fixed", "manifest_sha256": sha,
        "manifest_url": "https://registry.ollama.ai/v2/library/example/manifests/sha256:" + sha,
    }}))
    path = tmp_path / "manifest.json"
    path.write_bytes(raw)
    return artifacts.load_source(lock, path), raw, blobs


def test_wrong_manifest_digest_is_rejected_before_parsing(tmp_path: Path) -> None:
    source(tmp_path)
    (tmp_path / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="manifest digest"):
        artifacts.load_source(tmp_path / "candidates.json", tmp_path / "manifest.json")


@pytest.mark.parametrize("mutation", ["digest", "size", "runner", "conflict", "tag", "origin"])
def test_invalid_blob_or_source_cannot_be_staged(tmp_path: Path, mutation: str) -> None:
    _, raw, _ = source(tmp_path)
    manifest = json.loads(raw)
    lock = json.loads((tmp_path / "candidates.json").read_text())
    if mutation == "digest":
        manifest["layers"][0]["digest"] = "sha256:../../outside"
    elif mutation == "size":
        manifest["layers"][0]["size"] = True
    elif mutation == "runner":
        manifest["runner"] = "unknown"
    elif mutation == "conflict":
        manifest["layers"][-1]["size"] += 1
    elif mutation == "tag":
        lock["ollama"]["model"] = "../example:fixed"
    else:
        lock["ollama"]["manifest_url"] = "https://other.example.com/manifest"
    raw = json.dumps(manifest).encode()
    sha = hashlib.sha256(raw).hexdigest()
    lock["ollama"]["manifest_sha256"] = sha
    if mutation != "origin":
        lock["ollama"]["manifest_url"] = "https://registry.ollama.ai/v2/library/example/manifests/sha256:" + sha
    (tmp_path / "manifest.json").write_bytes(raw)
    (tmp_path / "candidates.json").write_text(json.dumps(lock))
    with pytest.raises(ValueError):
        artifacts.load_source(tmp_path / "candidates.json", tmp_path / "manifest.json")


@pytest.mark.parametrize("workers", [2, 32])
def test_verified_unique_blobs_publish_exact_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workers: int) -> None:
    src, raw, blobs = source(tmp_path)
    calls: list[str] = []
    def download(url: str, **kwargs: Any) -> io.BytesIO:
        calls.append(url)
        return io.BytesIO(blobs[url.rsplit("/", 1)[-1]])
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", download)
    root = tmp_path / "models"
    receipt = artifacts.download(src, root, reserve_bytes=0, workers=workers)
    assert receipt["verified_blobs"] == 3
    assert receipt["verified_bytes"] == sum(map(len, blobs.values()))
    assert len(calls) == 3
    tag = root / "manifests/registry.ollama.ai/library/example/fixed"
    assert tag.read_bytes() == raw
    assert not list(root.rglob(".download-*"))
    artifacts.download(src, root, reserve_bytes=0, workers=1)
    assert len(calls) == 3


def test_bad_download_never_publishes_tag_or_partial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, _, _ = source(tmp_path)
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"wrong"))
    root = tmp_path / "models"
    with pytest.raises(ValueError):
        artifacts.download(src, root, reserve_bytes=0, workers=2)
    assert not (root / "manifests/registry.ollama.ai/library/example/fixed").exists()
    assert not list(root.rglob(".download-*"))


def test_existing_symlink_cannot_escape_root(tmp_path: Path) -> None:
    src, _, blobs = source(tmp_path)
    root = tmp_path / "models"
    (root / "blobs").mkdir(parents=True)
    digest, body = next(iter(blobs.items()))
    outside = tmp_path / "outside"
    outside.write_bytes(body)
    (root / "blobs" / digest.replace(":", "-")).symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        artifacts.download(src, root, reserve_bytes=0, workers=1)


def test_disk_reserve_refuses_before_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, _, _ = source(tmp_path)
    class Disk:
        free = 1
    monkeypatch.setattr(artifacts.shutil, "disk_usage", lambda _: Disk())
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("network must not start without the declared reserve")
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", forbidden)
    with pytest.raises(ValueError, match="disk"):
        artifacts.download(src, tmp_path / "models", reserve_bytes=100, workers=2)


def test_same_size_corrupt_existing_blob_refuses_before_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, _, blobs = source(tmp_path)
    root = tmp_path / "models"
    (root / "blobs").mkdir(parents=True)
    digest, body = next(iter(blobs.items()))
    (root / "blobs" / digest.replace(":", "-")).write_bytes(b"x" * len(body))
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("corrupt existing data must refuse before transfers")
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", forbidden)
    with pytest.raises(ValueError, match="digest"):
        artifacts.download(src, root, reserve_bytes=0, workers=1)


@pytest.mark.parametrize("missing", [False, True])
def test_verification_requires_the_exact_published_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: bool) -> None:
    src, _, blobs = source(tmp_path)
    monkeypatch.setattr(artifacts.urllib.request, "urlopen",
                        lambda url, **kwargs: io.BytesIO(blobs[url.rsplit("/", 1)[-1]]))
    root = tmp_path / "models"
    artifacts.download(src, root, reserve_bytes=0, workers=2)
    tag = root / "manifests/registry.ollama.ai/library/example/fixed"
    if missing:
        tag.unlink()
    else:
        tag.write_bytes(b"different manifest")
    with pytest.raises(ValueError, match="manifest"):
        artifacts.verify(src, root)


def test_boolean_lock_version_is_not_a_schema_version(tmp_path: Path) -> None:
    source(tmp_path)
    p = tmp_path / "candidates.json"
    lock = json.loads(p.read_text())
    lock["schema_version"] = True
    p.write_text(json.dumps(lock))
    with pytest.raises(ValueError):
        artifacts.load_source(p, tmp_path / "manifest.json")


@pytest.mark.parametrize("workers", [0, 33, True])
def test_worker_bound_refuses_before_creating_store(tmp_path: Path, workers: int) -> None:
    src, _, _ = source(tmp_path)
    root = tmp_path / "models"
    with pytest.raises(ValueError, match="workers"):
        artifacts.download(src, root, reserve_bytes=0, workers=workers)
    assert not root.exists()


@pytest.mark.parametrize("failure", ["server", "partial", "short_eof", "rate_limit"])
def test_transient_transfer_retries_without_appending_partial_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    src, _, blobs = source(tmp_path)
    target = next(iter(blobs))
    calls: dict[str, int] = {}
    delays: list[float] = []
    class Partial(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            if self.tell():
                raise TimeoutError("temporary read timeout")
            return super().read(5)
    def fetch(url: str, **kwargs: Any) -> io.BytesIO:
        digest = url.rsplit("/", 1)[-1]
        calls[digest] = calls.get(digest, 0) + 1
        if digest == target and calls[digest] == 1:
            if failure == "partial":
                return Partial(blobs[digest])
            if failure == "short_eof":
                return io.BytesIO(blobs[digest][:5])
            headers = Message()
            if failure == "rate_limit":
                headers["Retry-After"] = "30"
            raise urllib.error.HTTPError(url, 429 if failure == "rate_limit" else 503, "temporary", headers, None)
        return io.BytesIO(blobs[digest])
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", fetch)
    monkeypatch.setattr(artifacts.time, "sleep", delays.append)
    root = tmp_path / "models"
    assert artifacts.download(src, root, reserve_bytes=0, workers=1)["verified_blobs"] == 3
    assert calls[target] == 2
    assert delays == ([30.0] if failure == "rate_limit" else [1.0])
    assert artifacts.verify(src, root)["verified_bytes"] == sum(map(len, blobs.values()))
    assert not list(root.rglob(".download-*"))


@pytest.mark.parametrize("code,attempts,retry_after", [(404, 1, None), (503, 3, None), (429, 1, "120")])
def test_permanent_or_exhausted_transfer_does_not_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, attempts: int, retry_after: str | None,
) -> None:
    src, _, _ = source(tmp_path)
    calls = []
    def fetch(url: str, **kwargs: Any) -> io.BytesIO:
        calls.append(url)
        headers = Message()
        if retry_after is not None:
            headers["Retry-After"] = retry_after
        raise urllib.error.HTTPError(url, code, "failure", headers, None)
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", fetch)
    monkeypatch.setattr(artifacts.time, "sleep", lambda _: None)
    root = tmp_path / "models"
    with pytest.raises(ValueError):
        artifacts.download(src, root, reserve_bytes=0, workers=1)
    assert len(calls) == attempts
    assert not (root / "manifests").exists()
    assert not list(root.rglob(".download-*"))


def test_first_failure_survives_secondary_cancel_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    src, _, blobs = source(tmp_path)
    target = next(iter(blobs))
    def fetch(url: str, **kwargs: Any) -> io.BytesIO:
        raise urllib.error.HTTPError(url + "?secret=hidden", 404, "private server text", Message(), None)
    def secondary_first(futures: list[Any]) -> list[Any]:
        artifacts.concurrent.futures.wait(futures)
        return list(reversed(futures))
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", fetch)
    monkeypatch.setattr(artifacts.concurrent.futures, "as_completed", secondary_first)
    with pytest.raises(ValueError):
        artifacts.download(src, tmp_path / "models", reserve_bytes=0, workers=1)
    err = capsys.readouterr().err
    assert "HTTPError:404" in err
    assert target in err
    assert "hidden" not in err and "private server text" not in err


def test_same_size_bad_digest_is_never_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    src, _, blobs = source(tmp_path)
    calls: list[str] = []
    def fetch(url: str, **kwargs: Any) -> io.BytesIO:
        calls.append(url)
        return io.BytesIO(b"x" * len(blobs[url.rsplit("/", 1)[-1]]))
    monkeypatch.setattr(artifacts.urllib.request, "urlopen", fetch)
    with pytest.raises(ValueError):
        artifacts.download(src, tmp_path / "models", reserve_bytes=0, workers=1)
    assert len(calls) == 1
