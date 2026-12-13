"""Freeze synthetic qualification inputs without loading or selecting an engine.

The counter must render the complete request using a pinned tokenizer/template.
Offline counts remain unverified until the actual candidate independently recounts
all frozen requests. Neither count agreement nor configured context proves capacity.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

CONTEXT = 262144
RESERVE = 8192
BANDS = (1, 8, 24, 120, 248)
Counter = Callable[[dict[str, Any]], int]
Observer = Callable[[], dict[str, Any]]
FILLER = {
    "incident": "Incident entry {index}: service amber; observed state stable; cause unconfirmed.",
    "inventory": "Inventory row {index}: component cedar; received 7; dispatched 2; remaining 5.",
    "calendar": "Calendar entry {index}: project hazel; scheduled review; coordinator team-c.",
}
HISTORY = [
    {"role": "user", "content": "Look up order-a using lookup_order."},
    {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "fixture-call-a",
                "type": "function",
                "function": {"name": "lookup_order", "arguments": '{"order_id":"order-a"}'},
            }
        ],
    },
    {
        "role": "tool",
        "tool_call_id": "fixture-call-a",
        "content": '{"order_id":"order-a","status":"shipped"}',
    },
]
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Look up a fixture order.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    }
]


def _bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(_bytes(value)).hexdigest()


def _canonical_body(body: dict[str, Any]) -> dict[str, Any]:
    # write_bundle sorts object keys. Count the same ordering that is later sent:
    # tool schemas can be rendered verbatim into a model's prompt template.
    canonical: dict[str, Any] = json.loads(_bytes(body))
    return canonical


def _count(counter: Counter, body: dict[str, Any]) -> int:
    value = counter(_canonical_body(body))
    if type(value) is not int or value <= 0:
        raise ValueError("invalid rendered token count")
    return value


def _fit(
    counter: Counter, case_id: str, family: str, target: int, cap: int, *,
    reasoning_effort: str, sampling_policy: str, history: bool = False,
    output_format: str = "prompt",
) -> dict[str, Any]:
    expected = {
        key: hashlib.sha256(f"qwen4-fixtures-v1:{case_id}:{key}".encode()).hexdigest()[:16]
        for key in ("early", "middle", "late")
    }

    def render(records: int) -> dict[str, Any]:
        lines = [f"Document {case_id}. Retrieve the three Fact values: early, middle, late."]
        points = {records // 10: "early", records // 2: "middle", records * 9 // 10: "late"}
        for index in range(records):
            key = points.get(index)
            lines.append(
                f"Fact {key}: {expected[key]}."
                if key
                else FILLER[family].format(index=f"{index:06d}")
            )
        lines.append("Return only a JSON object with the exact early, middle and late values.")
        if history:
            lines.append(
                "Also include order_status from the earlier tool reply. Do not call the tool again."
            )
        body: dict[str, Any] = {
            "messages": copy.deepcopy(HISTORY) if history else [],
            "reasoning_effort": reasoning_effort,
            "temperature": 0,
            "seed": 0,
            "max_tokens": cap,
        }
        if output_format == "json_object":
            body["response_format"] = {"type": "json_object"}
        if sampling_policy == "qwen4-thinking-half-output":
            body.update({
                "temperature": 1.0,
                "top_p": 0.95,
                "top_k": 20,
                "min_p": 0.0,
                "presence_penalty": 0.0,
                "repetition_penalty": 1.0,
                "thinking_token_budget": cap // 2,
            })
        body["messages"].append({"role": "user", "content": "\n".join(lines)})
        if history:
            body["tools"] = copy.deepcopy(TOOLS)
        return _canonical_body(body)

    # Bracket using actual rendered counts, limiting large intermediate documents.
    low, high = 16, 16
    best: tuple[dict[str, Any], int] | None = None
    while high <= CONTEXT:
        body = render(high)
        tokens = _count(counter, body)
        if tokens > target:
            break
        best = body, tokens
        low, high = high + 1, high * 2
    high = min(high, CONTEXT)
    while low <= high:
        middle = (low + high) // 2
        body = render(middle)
        tokens = _count(counter, body)
        if tokens <= target:
            best = body, tokens
            low = middle + 1
        else:
            high = middle - 1
    if best is None or target - best[1] > 128:
        raise ValueError("cannot fit rendered count within frozen tolerance")
    if history:
        expected["order_status"] = "shipped"
    return {
        "id": case_id,
        "family": family,
        "body": best[0],
        "body_sha256": digest(best[0]),
        "prompt_tokens": best[1],
        "target_tokens": target,
        "output_cap": cap,
        "expected": expected,
        "expected_outcome": "exact_json_and_stop",
    }


def build_suite(
    counter: Counter, *, provenance: dict[str, Any], reasoning_effort: str = "high",
    sampling_policy: str = "deterministic", output_format: str = "prompt",
) -> dict[str, Any]:
    if output_format not in ("prompt", "json_object"):
        raise ValueError("unsupported output format")
    if reasoning_effort not in ("high", "low", "none"):
        raise ValueError("unsupported reasoning setting")
    if sampling_policy not in ("deterministic", "qwen4-thinking-half-output") or (
        sampling_policy == "qwen4-thinking-half-output" and reasoning_effort == "none"
    ):
        raise ValueError("unsupported sampling policy for reasoning setting")
    if (
        provenance.get("kind") not in ("offline_reference", "native_rendered")
        or not isinstance(provenance.get("implementation"), str)
        or not provenance["implementation"]
        or any(
            not isinstance(provenance.get(key), str)
            or not re.fullmatch(r"[0-9a-f]{64}", provenance[key])
            for key in ("tokenizer_sha256", "template_sha256")
        )
    ):
        raise ValueError("pinned tokenizer and renderer provenance required")
    cases = [
        _fit(
            counter, f"speed-{band}k-p{prompt}", family, band * 1024, 512,
            reasoning_effort=reasoning_effort, sampling_policy=sampling_policy, output_format=output_format,
        )
        for band in BANDS
        for prompt, family in enumerate(("incident", "inventory"), 1)
    ]
    cases += [
        _fit(
            counter, f"capacity-{index}", family, CONTEXT - RESERVE, RESERVE,
            reasoning_effort=reasoning_effort, sampling_policy=sampling_policy, output_format=output_format,
        )
        for index, family in enumerate(FILLER, 1)
    ]
    cases.append(
        _fit(
            counter, "tool-history", "incident", CONTEXT - RESERVE, RESERVE,
            reasoning_effort=reasoning_effort, sampling_policy=sampling_policy, output_format=output_format, history=True,
        )
    )
    cases.append(
        _fit(
            counter, "warm-base", "calendar", CONTEXT - RESERVE - 4096, RESERVE,
            reasoning_effort=reasoning_effort, sampling_policy=sampling_policy, output_format=output_format,
        )
    )
    overflow = {
        "messages": [{"role": "user", "content": "Reply with READY and nothing else."}],
        "reasoning_effort": "none",
        "temperature": 0,
        "seed": 0,
        "max_tokens": CONTEXT,
    }
    cases.append(
        {
            "id": "total-context-overflow",
            "body": overflow,
            "body_sha256": digest(overflow),
            "prompt_tokens": _count(counter, overflow),
            "output_cap": CONTEXT,
            "expected_outcome": "explicit_context_budget_refusal",
            "request_timeout_s": 20,
        }
    )
    by_id = {case["id"]: case for case in cases}
    speed = [
        {
            "id": f"speed-{band}k-p{prompt}-r{repeat}-{cache}",
            "fixture_id": f"speed-{band}k-p{prompt}",
            "band_k": band,
            "prompt": prompt,
            "repeat": repeat,
            "cache": cache,
            "body_sha256": by_id[f"speed-{band}k-p{prompt}"]["body_sha256"],
        }
        for repeat in range(1, 4)
        for band in (BANDS if repeat % 2 else tuple(reversed(BANDS)))
        for prompt in ((1, 2) if repeat % 2 else (2, 1))
        for cache in ("cold", "warm")
    ]
    overhead = [
        {
            "id": f"overhead-{band}k-r{repeat}-{collection}",
            "fixture_id": f"speed-{band}k-p1",
            "band_k": band,
            "repeat": repeat,
            "collection": collection,
            "cache": "warm",
            "body_sha256": by_id[f"speed-{band}k-p1"]["body_sha256"],
        }
        for repeat in range(1, 4)
        for band in (8, 248)
        for collection in (("minimum", "production") if repeat % 2 else ("production", "minimum"))
    ]
    result = {
        "schema_version": 1,
        "context": CONTEXT,
        "reserved_generation": RESERVE,
        "qualified": False,
        "native_counts_verified": False,
        "count_provenance": copy.deepcopy(provenance),
        "cases": cases,
        "speed_schedule": speed,
        "overhead_schedule": overhead,
        "continuation": {
            "base_id": "warm-base",
            "assistant_message": "actual accepted base response",
            "user_content": "Repeat the same three Fact values as JSON, using the original document.",
            "output_cap": RESERVE,
            "cache_reuse_verified": False,
        },
        "cache_protocol": {
            "cold": "prove empty prefix cache before each cold observation",
            "warm": "immediate repeat of the identical frozen request; require native cache-hit evidence",
            "warmups": "record separately; never include in speed or overhead cells",
            "restart": "if used to clear cache, exclude load and run separately recorded warmup before measurement",
        },
    }
    result["bundle_sha256"] = digest(result)
    return result


def _validate(bundle: dict[str, Any]) -> None:
    if bundle.get("bundle_sha256") != digest(
        {k: v for k, v in bundle.items() if k != "bundle_sha256"}
    ):
        raise ValueError("bundle digest mismatch")
    if bundle.get("schema_version") != 1 or bundle.get("context") != CONTEXT:
        raise ValueError("unsupported fixture schema or context")
    for case in bundle["cases"]:
        if case["body_sha256"] != digest(case["body"]):
            raise ValueError("request body digest mismatch")


def materialize_continuation(
    bundle: dict[str, Any], assistant: dict[str, Any], counter: Counter
) -> dict[str, Any]:
    _validate(bundle)
    base = next(case for case in bundle["cases"] if case["id"] == "warm-base")
    if (
        assistant.get("role") != "assistant"
        or not isinstance(assistant.get("content"), str)
        or set(assistant) - {"role", "content", "reasoning", "reasoning_content"}
    ):
        raise ValueError("actual completed assistant message required")
    try:
        accepted = json.loads(assistant["content"]) == base["expected"]
    except ValueError:
        accepted = False
    if not accepted:
        raise ValueError("base answer did not pass exact retrieval")
    body = copy.deepcopy(base["body"])
    body["messages"] += [
        copy.deepcopy(assistant),
        {"role": "user", "content": bundle["continuation"]["user_content"]},
    ]
    body = _canonical_body(body)
    tokens = _count(counter, body)
    if tokens + RESERVE > CONTEXT:
        raise ValueError("continuation exceeds total context")
    return {
        "id": "warm-continuation",
        "base_body_sha256": base["body_sha256"],
        "body": body,
        "body_sha256": digest(body),
        "prompt_tokens": tokens,
        "output_cap": RESERVE,
        "expected": base["expected"],
        "cache_reuse_verified": False,
        "qualified": False,
    }


def verify_native_counts(
    bundle: dict[str, Any], counter: Counter, observe: Observer
) -> dict[str, Any]:
    _validate(bundle)
    before = copy.deepcopy(observe())
    if (
        before.get("state") != "ready"
        or before.get("loaded_context") != CONTEXT
        or not before.get("profile_fingerprint")
        or not before.get("generation")
    ):
        raise ValueError("ready 256K identity required")
    for case in bundle["cases"]:
        if _count(counter, case["body"]) != case["prompt_tokens"]:
            raise ValueError(f"native rendered count mismatch for {case['id']}")
    if observe() != before:
        raise ValueError("native identity changed during count verification")
    return {
        "bundle_sha256": bundle["bundle_sha256"],
        "counts_match": True,
        "identity": before,
        "verified_cases": len(bundle["cases"]),
        "qualified": False,
    }


def write_bundle(path: Path, bundle: dict[str, Any]) -> str:
    _validate(bundle)
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("fixture output contains a symlink")
    data = _bytes(bundle) + b"\n"
    if len(data) > 64 * 1024**2:
        raise ValueError("fixture bundle exceeds size limit")
    fd, name = tempfile.mkstemp(prefix=".fixtures-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return hashlib.sha256(data).hexdigest()


def read_bundle(path: Path, expected_sha256: str) -> dict[str, Any]:
    if path.is_symlink() or path.stat().st_size > 64 * 1024**2:
        raise ValueError("invalid fixture input")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("fixture file digest mismatch")
    bundle: dict[str, Any] = json.loads(data)
    _validate(bundle)
    return bundle
