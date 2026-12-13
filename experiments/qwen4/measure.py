#!/usr/bin/env python3
"""Bounded per-request measurement for an already approved, isolated Qwen4 window.

No engine lifecycle operations. Output contains counts/timings and text digests, never
prompt bodies or response text. Retain task outputs separately for rubric review.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

CONTEXT = 262144
RESTORE_RESERVE_S = 20 * 60


def can_start(*, now: float, deadline: float, estimated_s: float) -> bool:
    return all(math.isfinite(v) for v in (now, deadline, estimated_s)) and (
        estimated_s > 0 and now + estimated_s <= deadline - RESTORE_RESERVE_S
    )


def _count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


async def measure(
    client: httpx.AsyncClient, body: dict[str, Any], *, expected_tokens: int, output_cap: int,
    timeout_s: float = 600, cancel_after_content: bool = False,
    output_sink: Callable[[str, str], None] | None = None,
    reasoning_field: str = "reasoning_content",
) -> dict[str, Any]:
    if (type(expected_tokens) is not int or expected_tokens <= 0
        or type(output_cap) is not int or output_cap <= 0
        or expected_tokens + output_cap > CONTEXT):
        raise ValueError("input plus output exceeds the declared serving window")
    if reasoning_field not in ("reasoning_content", "reasoning"):
        raise ValueError("unsupported reasoning field")
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("request timeout must be finite and positive")
    request = {**body, "stream": True, "max_tokens": output_cap,
               "stream_options": {"include_usage": True}}
    start = time.monotonic()
    result: dict[str, Any] = {
        "started_at": time.time(), "outcome": "partial", "http_status": None,
        "request_id": None, "first_event_s": None, "first_reasoning_s": None,
        "first_answer_s": None, "first_content_s": None, "elapsed_s": None,
        "prompt_tokens": None, "completion_tokens": None, "reasoning_tokens": None,
        "cached_tokens": None, "finish_reason": None, "input_verified": False,
        "reasoning_field": reasoning_field, "reasoning_field_mismatch": False,
        "prefill_tokens_s": None, "decode_tokens_s": None,
        "timing_source": "HTTP client observation; phase rates unavailable",
        "request_sha256": hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
    }
    answer, reasoning = hashlib.sha256(), hashlib.sha256()
    done, invalid, usage_seen = False, False, False
    try:
        async with asyncio.timeout(timeout_s):
            async with client.stream("POST", "/v1/chat/completions", json=request, timeout=timeout_s) as response:
                result["http_status"] = response.status_code
                if response.status_code != 200:
                    result["outcome"] = "refused"
                else:
                    async for line in response.aiter_lines():
                        elapsed = time.monotonic() - start
                        if elapsed >= timeout_s:
                            result["outcome"] = "timeout"
                            break
                        if len(line) > 2 * 1024 * 1024:
                            invalid = True
                            break
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            done = True
                            break
                        event = json.loads(data)
                        if not isinstance(event, dict):
                            invalid = True
                            break
                        if result["first_event_s"] is None:
                            result["first_event_s"] = elapsed
                        if isinstance(event.get("id"), str):
                            # Store a digest: arbitrary runtime IDs can contain deployment details.
                            result["request_id"] = hashlib.sha256(event["id"].encode()).hexdigest()[:24]
                        if "error" in event:
                            invalid = True
                            result["outcome"] = "error"
                        usage = event.get("usage")
                        if isinstance(usage, dict):
                            if usage_seen:
                                invalid = True
                            usage_seen = True
                            result["prompt_tokens"] = _count(usage.get("prompt_tokens"))
                            result["completion_tokens"] = _count(usage.get("completion_tokens"))
                            for section, key in (
                                ("prompt_tokens_details", "cached_tokens"),
                                ("completion_tokens_details", "reasoning_tokens"),
                            ):
                                details = usage.get(section)
                                result[key] = _count(details.get(key)) if isinstance(details, dict) else None
                        choices = event.get("choices", [])
                        if not isinstance(choices, list):
                            invalid = True
                            break
                        for choice in choices:
                            if not isinstance(choice, dict):
                                invalid = True
                                continue
                            if choice.get("finish_reason") is not None:
                                result["finish_reason"] = choice["finish_reason"]
                            delta = choice.get("delta", {})
                            if not isinstance(delta, dict):
                                invalid = True
                                continue
                            other = "reasoning" if reasoning_field == "reasoning_content" else "reasoning_content"
                            if delta.get(other) not in (None, ""):
                                invalid = True
                                result["reasoning_field_mismatch"] = True
                            for field, timer, hasher in (
                                (reasoning_field, "first_reasoning_s", reasoning),
                                ("content", "first_answer_s", answer),
                            ):
                                value = delta.get(field)
                                if isinstance(value, str) and value:
                                    if result[timer] is None:
                                        result[timer] = elapsed
                                    if result["first_content_s"] is None:
                                        result["first_content_s"] = elapsed
                                    hasher.update(value.encode())
                                    if output_sink:
                                        output_sink(field, value)
                        if cancel_after_content and result["first_content_s"] is not None:
                            result["outcome"] = "cancelled"
                            break
    except TimeoutError:
        result["outcome"] = "timeout"
    except (httpx.HTTPError, ValueError, OSError):
        result["outcome"] = "error"
    result["elapsed_s"] = time.monotonic() - start
    result["input_verified"] = result["prompt_tokens"] == expected_tokens
    counts_valid = (
        result["input_verified"] and type(result["completion_tokens"]) is int
        and 0 < result["completion_tokens"] <= output_cap
        and (result["cached_tokens"] is None or result["cached_tokens"] <= expected_tokens)
        and (result["reasoning_tokens"] is None or result["reasoning_tokens"] <= result["completion_tokens"])
    )
    if (result["outcome"] == "partial" and done and not invalid and counts_valid
        and result["finish_reason"] in ("stop", "length", "tool_calls")):
        result["outcome"] = "completed"
    result["answer_sha256"] = answer.hexdigest()
    result["reasoning_sha256"] = reasoning.hexdigest()
    return result


def build_document(
    count: Callable[[dict[str, Any]], int], *, target: int, seed: str,
) -> tuple[dict[str, Any], int, dict[str, str]]:
    """Fit deterministic records to actual rendered counts, never truncate a request."""
    if type(target) is not int or not 1024 <= target <= CONTEXT - 8192 or not seed:
        raise ValueError("unsupported frozen document target")
    expected = {
        key: hashlib.sha256((seed + ":" + key).encode()).hexdigest()[:16]
        for key in ("early", "middle", "late")
    }

    def render(records: int) -> dict[str, Any]:
        lines = [f"Document {seed}. Return the early, middle and late secret values as JSON."]
        points = {records // 10: "early", records // 2: "middle", records * 9 // 10: "late"}
        for index in range(records):
            key = points.get(index)
            lines.append(
                f"Fact {key}: {expected[key]}." if key else
                f"Record {index}: amber birch cedar dune elm fern grove hazel."
            )
        lines.append("Use only the three Fact lines. Return all three exact values.")
        return {"messages": [{"role": "user", "content": "\n".join(lines)}]}

    low, high = 32, target
    best: tuple[dict[str, Any], int] | None = None
    while low <= high:
        middle = (low + high) // 2
        body = render(middle)
        tokens = count(body)
        if type(tokens) is not int or tokens <= 0:
            raise ValueError("invalid runtime token count")
        if tokens <= target:
            best = body, tokens
            low = middle + 1
        else:
            high = middle - 1
    if best is None or target - best[1] > 128:
        raise ValueError("could not fit document inside the declared token tolerance")
    return best[0], best[1], expected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="private mode-600 endpoint/auth/window settings")
    parser.add_argument("--request", type=Path, required=True, help="frozen request with expected rendered input count")
    parser.add_argument("--output", type=Path, required=True, help="new private measurement file")
    args = parser.parse_args()
    if args.config.is_symlink() or args.config.stat().st_mode & 0o777 != 0o600:
        parser.error("config must be a private mode-600 regular file")
    cfg = json.loads(args.config.read_text())
    frozen = json.loads(args.request.read_text())
    parsed = urlsplit(cfg["base_url"])
    if parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1") or parsed.username or parsed.password:
        parser.error("use an isolated loopback endpoint or reviewed SSH tunnel")
    if not can_start(now=time.time(), deadline=cfg["deadline"], estimated_s=cfg["request_timeout_s"]):
        parser.error("request would consume the restoration reserve")
    # Exclusive output creation occurs before inference, so a retry cannot overwrite evidence.
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    async def capture() -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=cfg["base_url"], headers={"Authorization": "Bearer " + cfg["api_key"]},
            trust_env=False,
        ) as client:
            return await measure(
                client, frozen["body"], expected_tokens=frozen["prompt_tokens"],
                output_cap=frozen["output_cap"], timeout_s=cfg["request_timeout_s"],
                reasoning_field=cfg.get("reasoning_field", "reasoning_content"),
            )
    with os.fdopen(fd, "w") as output:
        result = asyncio.run(capture())
        result.update(
            case_id=frozen["id"], profile_fingerprint=cfg["profile_fingerprint"],
            settings_sha256=cfg["settings_sha256"],
            path=cfg["path"], loaded_context=cfg["loaded_context"],
        )
        json.dump(result, output, indent=2)
        output.flush()
        os.fsync(output.fileno())
    return 0 if result["outcome"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
