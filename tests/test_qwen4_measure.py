"""Measurement checks never mistake HTTP event counts for model token usage."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SPEC = importlib.util.spec_from_file_location("qwen4_measure", Path(__file__).parents[1] / "experiments/qwen4/measure.py")
assert SPEC and SPEC.loader
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


async def test_stream_bursts_separate_reasoning_answer_and_native_usage() -> None:
    events = [
        {"id": "req-a", "choices": [{"delta": {"role": "assistant"}, "finish_reason": None}]},
        {"id": "req-a", "choices": [{"delta": {"reasoning_content": "thinking burst"}, "finish_reason": None}]},
        {"id": "req-a", "choices": [{"delta": {"content": "answer burst"}, "finish_reason": None}]},
        {"id": "req-a", "choices": [{"delta": {}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 1024, "completion_tokens": 19,
          "prompt_tokens_details": {"cached_tokens": 1000},
          "completion_tokens_details": {"reasoning_tokens": 9}}},
    ]
    body = "".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
    def serve(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream_options"]["include_usage"] is True
        return httpx.Response(200, text=body)
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.measure(client, {"model": "test", "messages": []}, expected_tokens=1024, output_cap=512)
    assert result["outcome"] == "completed"
    assert result["completion_tokens"] == 19 and result["reasoning_tokens"] == 9
    assert result["first_reasoning_s"] <= result["first_answer_s"]
    assert result["prefill_tokens_s"] is None and result["decode_tokens_s"] is None
    assert result["input_verified"] is True
    assert result["cached_tokens"] == 1000
    assert "answer burst" not in json.dumps(result)


@pytest.mark.parametrize("fault", ["missing_usage", "missing_done", "input_mismatch", "error", "duplicate_usage"])
async def test_partial_or_inconsistent_stream_never_becomes_success(fault: str) -> None:
    events = [{"choices": [{"delta": {"content": "answer"}, "finish_reason": "stop"}]}]
    usage = {"usage": {"prompt_tokens": 100 if fault == "input_mismatch" else 1024,
                       "completion_tokens": 5}, "choices": []}
    if fault != "missing_usage":
        events.append(usage)
    if fault == "duplicate_usage":
        events.append(usage)
    if fault == "error":
        events.append({"error": {"message": "private details", "code": "engine_error"}})
    body = "".join("data: " + json.dumps(e) + "\n\n" for e in events)
    if fault != "missing_done":
        body += "data: [DONE]\n\n"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)),
                     base_url="http://localhost") as client:
        result = await m.measure(client, {"messages": []}, expected_tokens=1024, output_cap=512)
    assert result["outcome"] != "completed"
    assert "private details" not in json.dumps(result)


def test_frozen_inputs_are_bounded_and_contain_three_distinct_needles() -> None:
    def count(body: dict) -> int:
        return len(body["messages"][0]["content"].split()) + 10
    body, tokens, expected = m.build_document(count, target=4096, seed="case-a")
    assert 4096 - 128 <= tokens <= 4096
    assert len(expected) == 3 and len(set(expected.values())) == 3
    text = body["messages"][0]["content"]
    assert all(value in text for value in expected.values())
    assert m.build_document(count, target=4096, seed="case-a") == (body, tokens, expected)


def test_window_reserve_refuses_to_begin_overrunning_request() -> None:
    assert m.can_start(now=100, deadline=1500, estimated_s=199)
    assert not m.can_start(now=100, deadline=1500, estimated_s=201)
    assert not m.can_start(now=100, deadline=100, estimated_s=1)


async def test_total_deadline_bounds_a_stream_that_keeps_sending_events() -> None:
    import asyncio
    import time
    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(20):
                await asyncio.sleep(.02)
                yield b'data: {"choices": [{"delta": {"content": "x"}}]}\n\n'
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, stream=Slow())), base_url="http://localhost") as client:
        started = time.monotonic()
        result = await m.measure(client, {"messages": []}, expected_tokens=1024,
                                 output_cap=512, timeout_s=.05)
        assert time.monotonic() - started < .2
    assert result["outcome"] == "timeout"


async def test_ollama_reasoning_dialect_is_explicit_and_measured() -> None:
    events = [
        {"choices": [{"delta": {"reasoning": "analysis segment"}, "finish_reason": None}]},
        {"choices": [{"delta": {"content": "answer"}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 1024, "completion_tokens": 12}},
    ]
    body = "".join("data: " + json.dumps(event) + "\n\n" for event in events) + "data: [DONE]\n\n"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)),
                                base_url="http://localhost") as client:
        result = await m.measure(client, {"messages": []}, expected_tokens=1024,
                                 output_cap=512, reasoning_field="reasoning")
    assert result["outcome"] == "completed"
    assert result["reasoning_field"] == "reasoning"
    assert result["first_reasoning_s"] <= result["first_answer_s"]
    assert result["reasoning_tokens"] is None


async def test_wrong_reasoning_dialect_cannot_silently_lose_phase_timing() -> None:
    events = [
        {"choices": [{"delta": {"reasoning": "analysis segment"}, "finish_reason": None}]},
        {"choices": [{"delta": {"content": "answer"}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 1024, "completion_tokens": 12}},
    ]
    body = "".join("data: " + json.dumps(event) + "\n\n" for event in events) + "data: [DONE]\n\n"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=body)),
                                base_url="http://localhost") as client:
        result = await m.measure(client, {"messages": []}, expected_tokens=1024, output_cap=512)
    assert result["outcome"] != "completed"
    assert result["reasoning_field_mismatch"] is True
