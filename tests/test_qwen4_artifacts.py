"""Artifact verification must bind every shard and tokenizer file before preparation."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("qwen4_artifacts", Path(__file__).parents[1] / "ops/splash_artifacts.py")
assert SPEC and SPEC.loader
artifacts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(artifacts)


def lock(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "assets"
    model = root / "example/model"
    model.mkdir(parents=True)
    files = []
    for name, body in [("config.json", b"{}"), ("tokenizer.json", b"tokenizer"),
                       ("model-00001.safetensors", b"weights")]:
        (model / name).write_bytes(body)
        files.append({"path": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    path = tmp_path / "lock.json"
    path.write_text(json.dumps({"schema_version": 1, "purpose": "test",
        "models": [{"repository": "example/model", "revision": "a" * 40, "files": files}]}))
    return path, root


def test_complete_asset_receipt_includes_small_files_and_shards(tmp_path: Path) -> None:
    path, root = lock(tmp_path)
    manifest = artifacts.load_lock(path)
    receipt = artifacts.verify(manifest, root)
    assert receipt["verified_bytes"] == 18
    assert len(receipt["models"]) == 1
    assert len(receipt["models"][0]["manifest_sha256"]) == 64
    (root / "example/model/tokenizer.json").write_bytes(b"tampered!")
    with pytest.raises(ValueError, match="digest"):
        artifacts.verify(manifest, root)


@pytest.mark.parametrize("mutation", ["traversal", "absolute", "duplicate", "revision", "digest", "size"])
def test_bad_lock_cannot_escape_or_weaken_verification(tmp_path: Path, mutation: str) -> None:
    path, _ = lock(tmp_path)
    doc = json.loads(path.read_text())
    model = doc["models"][0]
    entry = model["files"][0]
    if mutation == "traversal":
        entry["path"] = "../outside"
    elif mutation == "absolute":
        entry["path"] = "/outside"
    elif mutation == "duplicate":
        model["files"].append(entry.copy())
    elif mutation == "revision":
        model["revision"] = "main"
    elif mutation == "digest":
        entry["sha256"] = "wrong"
    else:
        entry["bytes"] = True
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        artifacts.load_lock(path)


def test_missing_shard_and_external_symlink_are_rejected(tmp_path: Path) -> None:
    path, root = lock(tmp_path)
    manifest = artifacts.load_lock(path)
    shard = root / "example/model/model-00001.safetensors"
    shard.unlink()
    with pytest.raises(ValueError):
        artifacts.verify(manifest, root)
    external = tmp_path / "external"
    external.write_bytes(b"weights")
    shard.symlink_to(external)
    with pytest.raises(ValueError):
        artifacts.verify(manifest, root)


def test_retained_model_lock_is_immutable_and_complete() -> None:
    path = Path(__file__).parents[1] / "experiments/qwen4/model-lock.json"
    manifest = artifacts.load_lock(path)
    assert artifacts.source_bytes(manifest) == 32969440632
    target = manifest["models"][0]
    assert len([f for f in target["files"] if f["path"].endswith(".safetensors")]) == 7
    assert {"tokenizer.json", "chat_template.jinja", "preprocessor_config.json"} <= {
        f["path"] for f in target["files"]}
