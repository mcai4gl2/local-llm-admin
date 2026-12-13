"""Strict context policy must be explicit, pinned, and fail closed on drift."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from local_llm_admin import splash_profiles as profiles

from .test_qwen4_profiles import NAME, QWEN4_SHA, qwen4_catalog
from .test_splash import catalog, write

POLICY = "strict_total_budget_v1"
SOURCE = b"""class Frontend:
    def _output_budget(self, requested, prompt_tokens, field):
        if len(prompt_tokens) >= self.max_context:
            raise ContextLengthError(len(prompt_tokens), self.max_context - 1)
        remaining = self.max_context - len(prompt_tokens)
        max_new = remaining if requested is None else requested
        if not isinstance(max_new, int) or isinstance(max_new, bool) or max_new <= 0:
            raise APIError(400, f"{field} must be a positive integer")
        return min(max_new, remaining)
"""


@pytest.fixture
def guard() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "ops/splash_context_guard.py"
    spec = importlib.util.spec_from_file_location("context_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def synthetic_guard(guard: ModuleType, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setattr(guard, "UPSTREAM_SHA256", hashlib.sha256(SOURCE).hexdigest())
    patched = SOURCE.replace(guard.OLD, guard.NEW)
    monkeypatch.setattr(guard, "PATCHED_SHA256", hashlib.sha256(patched).hexdigest())
    return guard


@pytest.mark.parametrize("requested,prompt,expected", [(8, 2, 8), (7, 2, 7), (None, 2, 8)])
def test_budget_boundary_and_omitted_budget(
    synthetic_guard: ModuleType, requested: int | None, prompt: int, expected: int
) -> None:
    ns = {}
    exec(synthetic_guard.patch_source(SOURCE), ns)
    assert (
        ns["Frontend"]._output_budget(
            SimpleNamespace(max_context=10), requested, [0] * prompt, "max_tokens"
        )
        == expected
    )


@pytest.mark.parametrize(
    "requested,prompt,code",
    [
        (9, 2, "context_length_exceeded"),
        (True, 2, "invalid_request_error"),
        (0, 2, "invalid_request_error"),
        (-1, 2, "invalid_request_error"),
        (1.5, 2, "invalid_request_error"),
        (1, 10, "context_length_exceeded"),
    ],
)
def test_budget_refusal(
    synthetic_guard: ModuleType, requested: Any, prompt: int, code: str
) -> None:
    class APIError(Exception):
        def __init__(self, status: int, message: str, code: str = "invalid_request_error") -> None:
            self.status, self.code = status, code

    class ContextLengthError(APIError):
        def __init__(self, *args: Any) -> None:
            super().__init__(400, "overflow", "context_length_exceeded")

    ns = {"APIError": APIError, "ContextLengthError": ContextLengthError}
    exec(synthetic_guard.patch_source(SOURCE), ns)
    with pytest.raises(APIError) as caught:
        ns["Frontend"]._output_budget(
            SimpleNamespace(max_context=10), requested, [0] * prompt, "max_tokens"
        )
    assert (caught.value.status, caught.value.code) == (400, code)


def test_installer_dry_run_apply_and_idempotence(
    tmp_path: Path, synthetic_guard: ModuleType
) -> None:
    runtime = tmp_path / "runtime"
    frontend = runtime / "server/frontend.py"
    frontend.parent.mkdir(parents=True)
    frontend.write_bytes(SOURCE)
    synthetic_guard.install(runtime, apply=False)
    assert frontend.read_bytes() == SOURCE
    synthetic_guard.install(runtime, apply=True)
    assert frontend.read_bytes() == synthetic_guard.patch_source(SOURCE)
    backup = frontend.with_suffix(".py.upstream")
    assert backup.read_bytes() == SOURCE
    synthetic_guard.install(runtime, apply=True)
    assert backup.read_bytes() == SOURCE
    frontend.write_bytes(b"drift")
    with pytest.raises(ValueError):
        synthetic_guard.install(runtime, apply=True)


@pytest.mark.parametrize("kind", ["file-link", "parent-link", "backup-drift", "owner-record"])
def test_installer_refuses_unsafe_targets(
    tmp_path: Path, synthetic_guard: ModuleType, kind: str
) -> None:
    runtime = tmp_path / "runtime"
    frontend = runtime / "server/frontend.py"
    frontend.parent.mkdir(parents=True)
    frontend.write_bytes(SOURCE)
    if kind == "file-link":
        other = tmp_path / "other"
        frontend.rename(other)
        frontend.symlink_to(other)
    elif kind == "parent-link":
        other = tmp_path / "other"
        frontend.parent.rename(other)
        frontend.parent.symlink_to(other)
    elif kind == "backup-drift":
        frontend.with_suffix(".py.upstream").write_text("drift")
    else:
        (tmp_path / "run").mkdir()
        (tmp_path / "run/splash.json").write_text("{}")
    with pytest.raises(ValueError):
        synthetic_guard.install(runtime, apply=True)


def test_context_policy_changes_identity_and_verifies_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, doc = qwen4_catalog(tmp_path)
    before = profiles.load_profiles(path, tmp_path)[NAME]
    doc["context_policy"] = POLICY
    write(path, doc)
    source = tmp_path / "runtime/server/frontend.py"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"guarded")
    monkeypatch.setattr(profiles, "STRICT_FRONTEND_SHA256", hashlib.sha256(b"guarded").hexdigest())
    write(
        tmp_path / "etc/runtime.json",
        {"runtime_version": "1.8.0", "runtime_sha256": QWEN4_SHA, "context_policy": POLICY},
    )
    after = profiles.load_profiles(path, tmp_path)[NAME]
    assert before.fingerprint != after.fingerprint
    assert after.public()["context_policy"] == POLICY
    source.write_bytes(b"drift")
    with pytest.raises(profiles.ProfileError):
        profiles.load_profiles(path, tmp_path, require_assets=False)


@pytest.mark.parametrize(
    "mutation", ["unknown", "legacy", "receipt", "source-missing", "source-link"]
)
def test_context_policy_refuses_unverifiable_runtime(tmp_path: Path, mutation: str) -> None:
    path, doc = catalog(tmp_path) if mutation == "legacy" else qwen4_catalog(tmp_path)
    doc["context_policy"] = "unknown" if mutation == "unknown" else POLICY
    write(path, doc)
    write(tmp_path / "etc/runtime.json", {"runtime_version": "1.8.0", "runtime_sha256": QWEN4_SHA})
    if mutation == "source-link":
        source = tmp_path / "runtime/server/frontend.py"
        source.parent.mkdir(parents=True)
        source.symlink_to(path)
    with pytest.raises(profiles.ProfileError):
        profiles.load_profiles(path, tmp_path, require_assets=False)


def test_pinned_hashes_match_between_installer_and_profile(guard: ModuleType) -> None:
    assert guard.PATCHED_SHA256 == profiles.STRICT_FRONTEND_SHA256


@pytest.mark.parametrize(
    "change", ["receipt-policy", "receipt-version", "receipt-extra", "source-link", "parent-link"]
)
def test_guarded_profile_rejects_each_independent_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    path, doc = qwen4_catalog(tmp_path)
    doc["context_policy"] = POLICY
    write(path, doc)
    source = tmp_path / "runtime/server/frontend.py"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"guarded")
    monkeypatch.setattr(profiles, "STRICT_FRONTEND_SHA256", hashlib.sha256(b"guarded").hexdigest())
    receipt = {"runtime_version": "1.8.0", "runtime_sha256": QWEN4_SHA, "context_policy": POLICY}
    write(tmp_path / "etc/runtime.json", receipt)
    profiles.load_profiles(path, tmp_path, require_assets=False)
    if change == "receipt-policy":
        del receipt["context_policy"]
    elif change == "receipt-version":
        receipt["runtime_version"] = "1.4.0"
    elif change == "receipt-extra":
        receipt["extra"] = "unreviewed"
    elif change == "source-link":
        other = tmp_path / "other"
        source.rename(other)
        source.symlink_to(other)
    else:
        other = tmp_path / "other"
        source.parent.rename(other)
        source.parent.symlink_to(other)
    write(tmp_path / "etc/runtime.json", receipt)
    with pytest.raises(profiles.ProfileError):
        profiles.load_profiles(path, tmp_path, require_assets=False)


def test_installer_invalidates_unchecked_hash_bytecode(
    tmp_path: Path, synthetic_guard: ModuleType
) -> None:
    import importlib.util
    import py_compile

    runtime = tmp_path / "runtime"
    source = runtime / "server/frontend.py"
    source.parent.mkdir(parents=True)
    source.write_bytes(SOURCE)
    cached = Path(importlib.util.cache_from_source(str(source)))
    py_compile.compile(str(source), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    assert cached.exists()
    synthetic_guard.install(runtime, apply=True)
    assert not cached.exists()
    # Reapplying must also invalidate stale bytecode left by an external extraction.
    cached.parent.mkdir(exist_ok=True)
    cached.write_bytes(b"stale")
    synthetic_guard.install(runtime, apply=True)
    assert not cached.exists()
