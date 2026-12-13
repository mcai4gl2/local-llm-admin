"""Frozen qualification inputs must retain full prompts and count provenance."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "qwen4_fixtures", Path(__file__).parents[1] / "experiments/qwen4/fixtures.py"
)
assert SPEC and SPEC.loader
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


def count(body: dict) -> int:
    return (
        sum(len(json.dumps(message)) for message in body["messages"]) // 4
        + len(json.dumps(body.get("tools", []))) // 4
        + 16
    )


@pytest.fixture(scope="module")
def bundle() -> dict:
    return m.build_suite(
        count,
        provenance={
            "kind": "offline_reference",
            "implementation": "test-counter-v1",
            "tokenizer_sha256": "a" * 64,
            "template_sha256": "b" * 64,
        },
    )


def test_complete_inputs_and_exact_speed_pairing(bundle: dict) -> None:
    cases = {c["id"]: c for c in bundle["cases"]}
    assert len(cases) == 16
    assert len(bundle["speed_schedule"]) == 60
    assert len(bundle["overhead_schedule"]) == 12
    for band in (1, 8, 24, 120, 248):
        for prompt in (1, 2):
            case = cases[f"speed-{band}k-p{prompt}"]
            assert band * 1024 - 128 <= case["prompt_tokens"] <= band * 1024
            assert case["output_cap"] == 512
            uses = [r for r in bundle["speed_schedule"] if r["fixture_id"] == case["id"]]
            assert len(uses) == 6
            assert {r["cache"] for r in uses} == {"cold", "warm"}
            assert all(r["body_sha256"] == case["body_sha256"] for r in uses)
    assert bundle["qualified"] is False
    assert bundle["native_counts_verified"] is False


def test_capacity_documents_are_distinct_and_keep_all_three_facts(bundle: dict) -> None:
    cases = [c for c in bundle["cases"] if c["id"].startswith("capacity-")]
    assert len(cases) == 3 and len({c["family"] for c in cases}) == 3
    assert len({c["body_sha256"] for c in cases}) == 3
    for case in cases:
        assert 253952 - 128 <= case["prompt_tokens"] <= 253952
        assert case["output_cap"] == 8192
        body = case["body"]
        assert count(body) == case["prompt_tokens"]
        content = body["messages"][-1]["content"]
        positions = [
            content.index(case["expected"][k]) / len(content) for k in ("early", "middle", "late")
        ]
        assert 0.04 < positions[0] < 0.2 and 0.4 < positions[1] < 0.6 and 0.8 < positions[2] < 0.96


def test_history_is_counted_with_tool_definitions_and_reply(bundle: dict) -> None:
    case = next(c for c in bundle["cases"] if c["id"] == "tool-history")
    assert [x["role"] for x in case["body"]["messages"]] == ["user", "assistant", "tool", "user"]
    assert case["body"]["tools"][0]["function"]["name"] == "lookup_order"
    assert json.loads(case["body"]["messages"][2]["content"])["status"] == "shipped"
    assert case["expected"]["order_status"] == "shipped"
    assert count(case["body"]) == case["prompt_tokens"]


def test_overflow_is_explicit_and_never_tagged_as_a_capacity_pass(bundle: dict) -> None:
    case = next(c for c in bundle["cases"] if c["id"] == "total-context-overflow")
    assert case["prompt_tokens"] + case["output_cap"] > 262144
    assert case["prompt_tokens"] < 1024
    assert case["expected_outcome"] == "explicit_context_budget_refusal"
    assert case["request_timeout_s"] == 20


def test_continuation_uses_actual_accepted_answer_and_preserves_prefix(bundle: dict) -> None:
    base = next(c for c in bundle["cases"] if c["id"] == "warm-base")
    assistant = {"role": "assistant", "content": json.dumps(base["expected"])}
    continuation = m.materialize_continuation(bundle, assistant, count)
    assert continuation["body"]["messages"][:-2] == base["body"]["messages"]
    assert continuation["body"]["messages"][-2] == assistant
    assert continuation["prompt_tokens"] + continuation["output_cap"] <= 262144
    assert continuation["cache_reuse_verified"] is False
    with pytest.raises(ValueError):
        m.materialize_continuation(bundle, {"role": "assistant", "content": "wrong facts"}, count)
    with pytest.raises(ValueError):
        m.materialize_continuation(bundle, assistant, lambda _: 262144)


def test_count_recheck_refuses_drift_or_owner_change(bundle: dict) -> None:
    identity = {
        "state": "ready",
        "profile_fingerprint": "example-256k",
        "loaded_context": 262144,
        "generation": "a",
    }
    receipt = m.verify_native_counts(bundle, count, lambda: identity)
    assert receipt["counts_match"] is True and receipt["qualified"] is False
    with pytest.raises(ValueError, match="count"):
        m.verify_native_counts(bundle, lambda body: count(body) + 1, lambda: identity)
    observations = iter([identity, {**identity, "generation": "b"}])
    with pytest.raises(ValueError, match="identity"):
        m.verify_native_counts(bundle, count, lambda: next(observations))


def test_bundle_write_is_exclusive_and_digest_bound(tmp_path: Path, bundle: dict) -> None:
    path = tmp_path / "inputs.json"
    digest = m.write_bundle(path, bundle)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert m.read_bundle(path, digest) == bundle
    with pytest.raises(FileExistsError):
        m.write_bundle(path, bundle)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest"):
        m.read_bundle(path, digest)


def test_untrusted_counts_and_provenance_are_rejected() -> None:
    with pytest.raises(ValueError):
        m.build_suite(
            lambda _: True,
            provenance={
                "kind": "offline_reference",
                "implementation": "test",
                "tokenizer_sha256": "a" * 64,
                "template_sha256": "b" * 64,
            },
        )
    with pytest.raises(ValueError):
        m.build_suite(count, provenance={"kind": "guessed"})


def test_body_mutation_cannot_reuse_previous_count_receipt(bundle: dict) -> None:
    changed = copy.deepcopy(bundle)
    changed["cases"][0]["body"]["messages"][0]["content"] += " extra"
    identity = {
        "state": "ready",
        "profile_fingerprint": "example-256k",
        "loaded_context": 262144,
        "generation": "a",
    }
    with pytest.raises(ValueError, match="digest"):
        m.verify_native_counts(changed, count, lambda: identity)


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "1024"])
def test_invalid_counter_result_is_not_an_estimate(value: object) -> None:
    provenance = {
        "kind": "offline_reference",
        "implementation": "test-counter-v1",
        "tokenizer_sha256": "a" * 64,
        "template_sha256": "b" * 64,
    }
    with pytest.raises(ValueError, match="count"):
        m.build_suite(lambda _: value, provenance=provenance)


def test_schedules_match_qualification_design(bundle: dict) -> None:
    spec = importlib.util.spec_from_file_location(
        "qwen4_design", Path(__file__).parents[1] / "experiments/qwen4/qualification.py"
    )
    assert spec and spec.loader
    design = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(design)
    for key, expected in (
        ("speed_schedule", design.speed_schedule()),
        ("overhead_schedule", design.overhead_schedule()),
    ):
        actual = bundle[key]
        assert [row["id"] for row in actual] == [row["id"] for row in expected]
        assert all(
            a[k] == value
            for a, e in zip(actual, expected, strict=True)
            for k, value in e.items()
            if k in a
        )


def test_symlink_output_cannot_publish_outside_declared_directory(
    tmp_path: Path, bundle: dict
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        m.write_bundle(link / "inputs.json", bundle)
    assert not list(outside.iterdir())


@pytest.mark.parametrize(
    "change", [{"state": "starting"}, {"loaded_context": 32768}, {"generation": ""}]
)
def test_count_verification_requires_ready_256k_owner(bundle: dict, change: dict) -> None:
    identity = {
        "state": "ready",
        "loaded_context": 262144,
        "profile_fingerprint": "example-256k",
        "generation": "a",
        **change,
    }
    with pytest.raises(ValueError, match="identity"):
        m.verify_native_counts(bundle, count, lambda: identity)


@pytest.mark.parametrize("effort", ["low", "none"])
def test_selected_reasoning_is_counted_before_fitting(effort: str, bundle: dict) -> None:
    observed: set[str] = set()

    def selected_count(body: dict) -> int:
        observed.add(body["reasoning_effort"])
        return count(body) + (43 if body["reasoning_effort"] == "low" else 7)

    selected = m.build_suite(
        selected_count, provenance=bundle["count_provenance"], reasoning_effort=effort
    )
    assert observed <= {effort, "none"}
    cases = {case["id"]: case for case in selected["cases"]}
    for case in selected["cases"]:
        expected = "none" if case["id"] == "total-context-overflow" else effort
        assert case["body"]["reasoning_effort"] == expected
        assert case["prompt_tokens"] == selected_count(case["body"])
        if "target_tokens" in case:
            assert 0 <= case["target_tokens"] - case["prompt_tokens"] <= 128
    for row in selected["speed_schedule"] + selected["overhead_schedule"]:
        assert row["body_sha256"] == m.digest(cases[row["fixture_id"]]["body"])
    base = cases["warm-base"]
    followup = m.materialize_continuation(
        selected, {"role": "assistant", "content": json.dumps(base["expected"])}, selected_count
    )
    assert followup["body"]["reasoning_effort"] == effort
    assert followup["prompt_tokens"] == selected_count(followup["body"])


@pytest.mark.parametrize("effort", ["off", "unknown", "", None, True, []])
def test_invalid_reasoning_is_refused_before_counting(effort: object, bundle: dict) -> None:
    def unexpected_count(_body: dict) -> int:
        pytest.fail("invalid reasoning must not invoke the counter")

    with pytest.raises(ValueError, match="reasoning"):
        m.build_suite(
            unexpected_count, provenance=bundle["count_provenance"], reasoning_effort=effort
        )


def test_explicit_high_preserves_default_bundle(bundle: dict) -> None:
    assert m.build_suite(
        count, provenance=bundle["count_provenance"], reasoning_effort="high"
    ) == bundle


def test_published_sampling_is_frozen_before_counting_and_reserves_half_output(bundle: dict) -> None:
    observed = []

    def sampled_count(body: dict) -> int:
        if body["reasoning_effort"] != "none":
            assert body["temperature"] == 1.0
            assert body["top_p"] == 0.95 and body["top_k"] == 20
            assert body["min_p"] == 0 and body["presence_penalty"] == 0
            assert body["repetition_penalty"] == 1 and body["seed"] == 0
            assert body["thinking_token_budget"] == body["max_tokens"] // 2
            observed.append(body["max_tokens"])
        return count(body) + (32 if body.get("thinking_token_budget") else 0)

    sampled = m.build_suite(
        sampled_count, provenance=bundle["count_provenance"],
        sampling_policy="qwen4-thinking-half-output",
    )
    assert set(observed) == {512, 8192}
    by_id = {case["id"]: case for case in sampled["cases"]}
    for case in sampled["cases"]:
        assert case["prompt_tokens"] == sampled_count(case["body"])
        assert case["body_sha256"] == m.digest(case["body"])
    for row in sampled["speed_schedule"] + sampled["overhead_schedule"]:
        assert row["body_sha256"] == by_id[row["fixture_id"]]["body_sha256"]
    base = by_id["warm-base"]
    continuation = m.materialize_continuation(
        sampled, {"role": "assistant", "content": json.dumps(base["expected"])}, sampled_count
    )
    assert continuation["body"]["thinking_token_budget"] == 4096
    assert continuation["body"]["temperature"] == 1
    original_overflow = next(c for c in bundle["cases"] if c["id"] == "total-context-overflow")
    assert by_id["total-context-overflow"] == original_overflow


@pytest.mark.parametrize("policy,effort", [("unknown", "high"), ("qwen4-thinking-half-output", "none")])
def test_invalid_sampling_policy_refused_before_counter(policy: str, effort: str, bundle: dict) -> None:
    def forbidden(body: dict) -> int:
        pytest.fail("invalid policy reached renderer")
    with pytest.raises(ValueError, match="sampling"):
        m.build_suite(
            forbidden, provenance=bundle["count_provenance"],
            sampling_policy=policy, reasoning_effort=effort,
        )


def test_explicit_deterministic_sampling_preserves_original_bundle(bundle: dict) -> None:
    assert m.build_suite(
        count, provenance=bundle["count_provenance"], sampling_policy="deterministic"
    ) == bundle


def test_tool_schema_order_is_frozen_before_native_count(tmp_path: Path) -> None:
    # Native templates serialize tool dictionaries; tokenization may depend on order.
    def order_sensitive_count(body: dict) -> int:
        adjustment = 0
        if body.get("tools"):
            function = body["tools"][0]["function"]
            adjustment = 1 if next(iter(function)) == "name" else 0
        return count(body) + adjustment

    original = m.build_suite(order_sensitive_count, provenance={
        "kind": "offline_reference", "implementation": "order-sensitive-test-counter",
        "tokenizer_sha256": "a" * 64, "template_sha256": "b" * 64,
    })
    path = tmp_path / "canonical.json"
    sha = m.write_bundle(path, original)
    restored = m.read_bundle(path, sha)
    for case in restored["cases"]:
        assert order_sensitive_count(case["body"]) == case["prompt_tokens"], case["id"]


def test_json_object_mode_is_explicit_before_count_and_preserved() -> None:
    seen: list[dict] = []
    def inspect(body: dict) -> int:
        seen.append(body)
        return count(body)
    bundle = m.build_suite(inspect, output_format="json_object", provenance={
        "kind": "offline_reference", "implementation": "structured-test-counter",
        "tokenizer_sha256": "a" * 64, "template_sha256": "b" * 64,
    })
    for body in seen:
        if body["max_tokens"] != 262144:
            assert body["response_format"] == {"type": "json_object"}
    for case in bundle["cases"]:
        if case["id"] != "total-context-overflow":
            assert case["body"]["response_format"] == {"type": "json_object"}
        else:
            assert "response_format" not in case["body"]
    base = next(c for c in bundle["cases"] if c["id"] == "warm-base")
    followup = m.materialize_continuation(bundle, {"role": "assistant", "content": json.dumps(base["expected"])}, count)
    assert followup["body"]["response_format"] == {"type": "json_object"}


def test_unknown_output_format_refused_before_count() -> None:
    with pytest.raises(ValueError, match="output format"):
        m.build_suite(lambda _: pytest.fail("unexpected counting"), output_format="forced-facts", provenance={})
