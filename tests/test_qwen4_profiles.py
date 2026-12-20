"""Versioned Qwen4 pilot configuration; synthetic assets never imply qualification."""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from local_llm_admin.splash_profiles import ProfileError, load_profiles

from .test_host_splash import host_control as host_control
from .test_splash import catalog, write

QWEN4_SHA = "b7c16546f663a8ba40270951248db0ee7c72ec482f644fa574cac30e80a9255a"
NAME = "qwen4-stock-4bit-256k"


def qwen4_catalog(root: Path) -> tuple[Path, dict]:
    path, doc = catalog(root)
    raw = copy.deepcopy(doc["profiles"]["stock-8bit-32k"])
    raw.update(
        label="Qwen4 stock 4-bit · 256K (pilot)", cohort="qwen4-stock-4bit",
        model="mlx-community/Qwen4-35B-A3B-4bit", prepared=NAME,
        max_context=262144, kv_format="nvfp4",
        execution={"cached_states": "exact", "activations": "bf16",
                   "ple_memory": "2G", "ple_file_cache": "off",
                   "expert_memory": "off", "max_concurrent_requests": 1},
    )
    target = Path(raw["target"]["path"])
    write(target / "config.json", {"model_type": "qwen4_moe",
                                   "quantization": {"bits": 4, "mode": "affine", "group_size": 64}})
    (target / "tokenizer.json").write_text("{}")
    (target / "tokenizer_config.json").write_text("{}")
    (target / "chat_template.jinja").write_text("template")
    (target / "preprocessor_config.json").write_text("{}")
    (target / "model.safetensors.index.json").write_text(
        '{"weight_map": {"weight": "model.safetensors"}}'
    )
    doc.update(schema_version=2, runtime_version="1.8.0", runtime_sha256=QWEN4_SHA,
               profiles={NAME: raw})
    (root / "prepared" / NAME / "tokenizer").mkdir(parents=True)
    write(root / "etc/receipts" / (NAME + ".json"), {
        "runtime_sha256": QWEN4_SHA, "prepared": str(root / "prepared" / NAME),
        "target_sha256": raw["target"]["sha256"], "draft_sha256": raw["draft"]["sha256"],
        "target_revision": raw["target"]["revision"], "draft_revision": raw["draft"]["revision"],
    })
    write(path, doc)
    return path, doc


@pytest.mark.parametrize("context", [32768, 131072, 262144])
@pytest.mark.parametrize("kv", ["bf16", "int8", "nvfp4"])
def test_qwen4_explicit_runtime_context_and_precision(tmp_path: Path, context: int, kv: str) -> None:
    path, doc = qwen4_catalog(tmp_path)
    doc["profiles"][NAME].update(max_context=context, kv_format=kv)
    write(path, doc)
    profile = load_profiles(path, tmp_path)[NAME]
    assert profile.runtime_version == "1.8.0"
    assert profile.runtime_sha256 == QWEN4_SHA
    assert profile.max_context == context and profile.kv_format == kv
    assert profile.public()["runtime_version"] == "1.8.0"
    assert profile.public()["kv_format"] == kv
    assert profile.public()["qualification"] == "unverified"
    assert profile.execution.max_concurrent_requests == 1


@pytest.mark.parametrize("mutation", ["old-runtime", "old-schema", "digest", "receipt", "cohort",
                                      "model", "context", "kv", "concurrency", "auto-memory",
                                      "activation", "extra-flag", "missing-execution"])
def test_qwen4_refuses_unaudited_combinations(tmp_path: Path, mutation: str) -> None:
    path, doc = qwen4_catalog(tmp_path)
    raw = doc["profiles"][NAME]
    if mutation == "old-runtime":
        doc["runtime_version"] = "1.4.0"
    elif mutation == "old-schema":
        doc["schema_version"] = 1
    elif mutation == "digest":
        doc["runtime_sha256"] = "0" * 64
    elif mutation == "receipt":
        write(tmp_path / "etc/receipts" / (NAME + ".json"), {})
    elif mutation == "cohort":
        raw["cohort"] = "modified-4bit"
    elif mutation == "model":
        raw["model"] = "example/modified-qwen4"
    elif mutation == "context":
        raw["max_context"] = 1048576
    elif mutation == "kv":
        raw["kv_format"] = "fp8"
    elif mutation == "concurrency":
        raw["execution"]["max_concurrent_requests"] = True
    elif mutation == "auto-memory":
        raw["execution"]["ple_memory"] = "auto"
    elif mutation == "activation":
        raw["execution"]["activations"] = "auto"
    elif mutation == "extra-flag":
        raw["execution"]["shell"] = "unsafe"
    else:
        del raw["execution"]
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


def test_legacy_profiles_keep_fingerprints_and_runtime_limits(tmp_path: Path) -> None:
    path, doc = catalog(tmp_path)
    before = load_profiles(path, tmp_path)["stock-8bit-32k"]
    assert before.runtime_version == "1.4.0"
    assert before.execution is None
    doc["profiles"]["stock-8bit-32k"]["max_context"] = 262144
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


def test_qwen4_execution_and_precision_are_fingerprinted(tmp_path: Path) -> None:
    path, doc = qwen4_catalog(tmp_path)
    before = load_profiles(path, tmp_path)[NAME]
    doc["profiles"][NAME]["execution"]["ple_memory"] = "1G"
    write(path, doc)
    after = load_profiles(path, tmp_path)[NAME]
    assert before.fingerprint != after.fingerprint
    assert before.target == after.target and before.prepared == after.prepared
    doc["profiles"][NAME]["kv_format"] = "int8"
    write(path, doc)
    assert load_profiles(path, tmp_path)[NAME].fingerprint != after.fingerprint


def test_qwen4_status_requires_schema_precision_and_freshness(tmp_path: Path) -> None:
    from .test_splash import captured_status
    path, _ = qwen4_catalog(tmp_path)
    profile = load_profiles(path, tmp_path)[NAME]
    status = captured_status(100, profile.model)
    status.update(schema_version=8, maximum_context_tokens=262144)
    status["identity"]["kv"]["format"] = "nvfp4"
    status["identity"]["cache"] = {"cached_states": "exact", "activations": "bf16"}
    status["memory_plan"]["model"]["kv_format"] = "nvfp4"
    status["transport"] = {"ready": True, "status_stale": False, "status_age_ms": 0}
    status["memory_plan"]["budget"] = {
        "configured_memory_limit_bytes": 40 * 1024**3, "maximum_batch_width": 1,
    }
    assert profile.matches_status(status)
    for keys, value in [
        (("schema_version",), 6), (("maximum_context_tokens",), 131072),
        (("identity", "cache", "activations"), "auto"),
        (("identity", "cache", "cached_states"), "int8"),
        (("memory_plan", "model", "kv_format"), "int8"),
        (("memory_plan", "budget", "maximum_batch_width"), 4),
        (("memory_plan", "budget", "configured_memory_limit_bytes"), 48 * 1024**3),
        (("transport", "status_stale"), True), (("transport", "status_age_ms"), 20),
    ]:
        broken = copy.deepcopy(status)
        at = broken
        for key in keys[:-1]:
            at = at[key]
        at[keys[-1]] = value
        assert not profile.matches_status(broken), keys
    del status["transport"]
    assert not profile.matches_status(status)


def test_model_list_checks_all_rows_and_refuses_duplicate_aliases(tmp_path: Path) -> None:
    path, _ = qwen4_catalog(tmp_path)
    profile = load_profiles(path, tmp_path)[NAME]
    rows = [{"id": name, "max_model_len": 262144} for name in (profile.model, *profile.aliases)]
    assert profile.matches_models({"data": rows})
    assert not profile.matches_models({"data": rows + [{"id": "extra", "max_model_len": 32768}]})
    assert not profile.matches_models({"data": rows + [rows[0]]})
    assert not profile.matches_models({"data": rows[:-1]})
    assert not profile.matches_models({"data": rows + [None]})


@pytest.mark.parametrize("strict_context", [False, True])
def test_qwen4_host_launch_binds_runtime_and_explicit_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host_control: object, strict_context: bool,
) -> None:
    from types import SimpleNamespace
    path, doc = qwen4_catalog(tmp_path)
    write(tmp_path / "etc/runtime.json", {
        "runtime_version": "1.8.0", "runtime_sha256": QWEN4_SHA,
    })
    env = tmp_path / "etc/splash.env"
    env.write_text("SPLASH_API_KEY=" + "s" * 40 + "\n")
    env.chmod(0o600)
    for rel in ("python/bin/python3", "engine/splash"):
        binary = tmp_path / "runtime" / rel
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.touch()
        binary.chmod(0o700)
    if strict_context:
        import hashlib
        doc["context_policy"] = "strict_total_budget_v1"
        write(path, doc)
        write(tmp_path / "etc/runtime.json", {
            "runtime_version": "1.8.0", "runtime_sha256": QWEN4_SHA,
            "context_policy": "strict_total_budget_v1",
        })
        source = tmp_path / "runtime/server/frontend.py"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"guarded")
        sha = hashlib.sha256(b"guarded").hexdigest()
        monkeypatch.setattr(host_control.profiles, "STRICT_FRONTEND_SHA256", sha)
        monkeypatch.setattr("local_llm_admin.splash_profiles.STRICT_FRONTEND_SHA256", sha)
    monkeypatch.setattr(host_control, "observe", lambda root: {"state": "absent"})
    monkeypatch.setattr(host_control, "_resident_guard", lambda root: None)
    monkeypatch.setattr(host_control, "listeners", lambda port: set())
    member = {"pid": 100, "started": 1.0, "role": "controller",
              "executable": str(tmp_path / "runtime/python/bin/python3")}
    monkeypatch.setattr(host_control, "_member", lambda *args: member)
    monkeypatch.setattr(host_control, "members", lambda *args: [member])
    monkeypatch.setattr(host_control, "details", lambda root: {"state": "ready", "processes": [member]})
    launches = []
    def launch(argv: list[str], **kwargs: object) -> object:
        launches.append(argv)
        return SimpleNamespace(pid=100, poll=lambda: None)
    monkeypatch.setattr(host_control.subprocess, "Popen", launch)
    host_control.start(tmp_path, NAME)
    argv = launches[0]
    if strict_context:
        assert argv[1:3] == ["--check-hash-based-pycs", "always"]
    else:
        assert "--check-hash-based-pycs" not in argv
    execution = load_profiles(path, tmp_path)[NAME].execution
    assert execution is not None
    at = argv.index("--cached-states")
    assert argv[at:at + len(execution.argv())] == execution.argv()
    for flag, expected in [
        ("--max-context", "262144"), ("--kv-format", "nvfp4"),
        ("--max-concurrent-requests", "1"), ("--cached-states", "exact"),
        ("--activations", "bf16"), ("--ple-memory", "2G"),
        ("--expert-memory", "off"), ("--max-memory", "40G"),
        ("--max-cache-disk", "0"), ("--weights", "original"),
    ]:
        assert argv[argv.index(flag) + 1] == expected
    assert "--api-key" not in argv and "--persistent-cache" not in argv
    write(tmp_path / "etc/runtime.json", {
        "runtime_version": "1.4.0", "runtime_sha256": QWEN4_SHA,
    })
    refusal = host_control.profiles.ProfileError if strict_context else host_control.HostError
    with pytest.raises(refusal):
        host_control.start(tmp_path, NAME)
    assert len(launches) == 1
    assert len(launches) == 1


def test_qwen4_without_recurrent_layers_reports_no_cached_states(tmp_path: Path) -> None:
    from .test_splash import captured_status
    path, _ = qwen4_catalog(tmp_path)
    profile = load_profiles(path, tmp_path)[NAME]
    status = captured_status(100, profile.model)
    status.update(schema_version=8, maximum_context_tokens=262144)
    status["identity"]["kv"]["format"] = "nvfp4"
    status["identity"]["cache"] = {"cached_states": "none", "activations": "bf16"}
    status["memory_plan"]["model"]["kv_format"] = "nvfp4"
    status["memory_plan"]["budget"] = {
        "configured_memory_limit_bytes": 40 * 1024**3, "maximum_batch_width": 1,
    }
    status["transport"] = {"ready": True, "status_stale": False, "status_age_ms": 0}
    assert profile.matches_status(status)
    status["identity"]["cache"]["cached_states"] = None
    assert not profile.matches_status(status)


@pytest.mark.parametrize("missing", ["tokenizer.json", "chat_template.jinja",
                                   "preprocessor_config.json", "model.safetensors.index.json"])
def test_qwen4_preflight_requires_tokenizer_template_vision_and_shard_index(
    tmp_path: Path, missing: str,
) -> None:
    path, doc = qwen4_catalog(tmp_path)
    target = Path(doc["profiles"][NAME]["target"]["path"])
    (target / missing).unlink()
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


def test_qwen4_preflight_rejects_missing_indexed_shard_and_path_escape(tmp_path: Path) -> None:
    import json
    path, doc = qwen4_catalog(tmp_path)
    target = Path(doc["profiles"][NAME]["target"]["path"])
    for name in ("missing.safetensors", "../escape.safetensors"):
        (target / "model.safetensors.index.json").write_text(
            json.dumps({"weight_map": {"a": "model.safetensors", "b": name}})
        )
        with pytest.raises(ProfileError):
            load_profiles(path, tmp_path)


@pytest.mark.parametrize("field,value", [
    ("ple_memory", "257G"), ("ple_memory", 2048), ("ple_memory", "0G"),
    ("cached_states", "int8"), ("activations", "auto"), ("ple_file_cache", "auto"),
    ("max_concurrent_requests", 4),
])
def test_qwen4_execution_rejects_implicit_or_out_of_budget_settings(
    tmp_path: Path, field: str, value: object,
) -> None:
    path, doc = qwen4_catalog(tmp_path)
    doc["profiles"][NAME]["execution"][field] = value
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


@pytest.mark.parametrize("document", [None, [], {}, {"data": None}])
def test_qwen4_readiness_rejects_missing_documents(tmp_path: Path, document: object) -> None:
    path, _ = qwen4_catalog(tmp_path)
    profile = load_profiles(path, tmp_path)[NAME]
    assert not profile.matches_status(document)
    assert not profile.matches_models(document)


@pytest.mark.parametrize("contents", ["[]", "{}", '{"weight_map": {}}', " " * 1_048_577])
def test_qwen4_shard_index_is_nonempty_bounded_json(tmp_path: Path, contents: str) -> None:
    path, doc = qwen4_catalog(tmp_path)
    target = Path(doc["profiles"][NAME]["target"]["path"])
    (target / "model.safetensors.index.json").write_text(contents)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


COMMUNITY_MODEL = "example/Qwen4-35B-A3B-Community-4bit"
COMMUNITY_COHORT = "qwen4-community-4bit"


def test_qwen4_community_has_distinct_identity_and_keeps_resource_contract(tmp_path: Path) -> None:
    path, doc = qwen4_catalog(tmp_path)
    stock = load_profiles(path, tmp_path)[NAME]
    doc["profiles"][NAME].update(cohort=COMMUNITY_COHORT, model=COMMUNITY_MODEL)
    write(path, doc)
    candidate = load_profiles(path, tmp_path)[NAME]
    assert candidate.fingerprint != stock.fingerprint
    assert candidate.public()["cohort"] == COMMUNITY_COHORT
    assert candidate.model == COMMUNITY_MODEL
    assert candidate.max_context == stock.max_context == 262144
    assert candidate.memory_gib == stock.memory_gib == 40
    assert candidate.execution == stock.execution
    assert candidate.runtime_sha256 == stock.runtime_sha256
    assert candidate.public()["qualification"] == "unverified"


@pytest.mark.parametrize("cohort,model", [
    ("qwen4-stock-4bit", COMMUNITY_MODEL),
    (COMMUNITY_COHORT, "mlx-community/Qwen4-35B-A3B-4bit"),
])
def test_qwen4_refuses_mismatched_checkpoint_cohort(tmp_path: Path, cohort: str, model: str) -> None:
    path, doc = qwen4_catalog(tmp_path)
    doc["profiles"][NAME].update(cohort=cohort, model=model)
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path, require_assets=False)


@pytest.mark.parametrize("mutation", ["receipt", "shard", "memory", "concurrency"])
def test_qwen4_community_retains_fail_closed_validation(tmp_path: Path, mutation: str) -> None:
    path, doc = qwen4_catalog(tmp_path)
    raw = doc["profiles"][NAME]
    raw.update(cohort=COMMUNITY_COHORT, model=COMMUNITY_MODEL)
    if mutation == "receipt":
        raw["target"]["revision"] = "b" * 40
    elif mutation == "shard":
        (Path(raw["target"]["path"]) / "model.safetensors").unlink()
    elif mutation == "memory":
        raw["memory_gib"] = 0
    else:
        raw["execution"]["max_concurrent_requests"] = 0
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)


@pytest.mark.parametrize("config", [
    {}, {"model_type": "unrelated", "quantization": {"bits": 4, "mode": "affine"}},
    {"model_type": "qwen4_moe", "quantization": {"bits": 8, "mode": "affine"}},
    {"model_type": "qwen4_moe", "quantization": {"bits": 4, "mode": "unknown"}},
])
def test_qwen4_community_requires_declared_architecture_and_quantization(
    tmp_path: Path, config: dict,
) -> None:
    path, doc = qwen4_catalog(tmp_path)
    raw = doc["profiles"][NAME]
    raw.update(cohort=COMMUNITY_COHORT, model=COMMUNITY_MODEL)
    write(Path(raw["target"]["path"]) / "config.json", config)
    write(path, doc)
    with pytest.raises(ProfileError):
        load_profiles(path, tmp_path)
