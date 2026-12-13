"""Task transcripts retain failures and execute only frozen fixture tool replies."""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SPEC = importlib.util.spec_from_file_location("qwen4_tasks", Path(__file__).parents[1] / "experiments/qwen4/tasks.py")
assert SPEC and SPEC.loader
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


async def observe() -> dict:
    return {"state": "ready", "profile": "test", "processes": [{"pid": 12}]}


def case() -> dict:
    return {"id": "tool-test", "body": {
        "messages": [{"role": "user", "content": "Look up item-a."}],
        "max_tokens": 128,
        "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {
            "type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"],
            "additionalProperties": False,
        }}}],
    }, "tool_replies": [{"id": "item-a", "count": 7}]}


def response(message: dict, finish: str = "stop") -> dict:
    return {"choices": [{"message": {"role": "assistant", **message}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


def call(arguments: str = '{"id":"item-a"}', name: str = "lookup") -> dict:
    return {"id": "call-a", "type": "function", "function": {"name": name, "arguments": arguments}}


async def test_tool_reply_is_frozen_and_original_request_is_preserved() -> None:
    task = case()
    original = copy.deepcopy(task)
    requests = []
    def serve(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return httpx.Response(200, json=response({"tool_calls": [call()]}, "tool_calls"))
        assert body["messages"][-1] == {
            "role": "tool", "tool_call_id": "call-a", "content": '{"id": "item-a", "count": 7}',
        }
        return httpx.Response(200, json=response({"content": "7"}))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, task, model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "completed"
    assert result["output_review"] == "pending"
    assert len(result["rounds"]) == 2
    assert len(result["rounds"][0]["request"]["messages"]) == 1
    assert task == original


@pytest.mark.parametrize(("tool", "finish"), [
    (call('{"id":"unknown"}'), "tool_calls"),
    (call(name="shell"), "tool_calls"),
    (call('{"id":"item-a","command":"delete"}'), "tool_calls"),
    (call(), "stop"),
])
async def test_unexpected_tool_requests_never_run_or_receive_fabricated_replies(tool: dict, finish: str) -> None:
    sent = []
    def serve(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=response({"tool_calls": [tool]}, finish))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "protocol_error"
    assert len(sent) == 1 and len(result["rounds"]) == 1


async def test_missing_required_tool_call_is_not_success() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json=response({"content": "Invented answer"}))),
        base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "missing_tool_calls"


@pytest.mark.parametrize("fault", ["missing_usage", "bool_usage", "length"])
async def test_incomplete_usage_and_length_are_retained_as_failures(fault: str) -> None:
    task = case()
    task["tool_replies"] = []
    result_body = response({"content": "Partial" if fault == "length" else "Answer"},
                           "length" if fault == "length" else "stop")
    if fault == "missing_usage":
        result_body.pop("usage")
    elif fault == "bool_usage":
        result_body["usage"]["completion_tokens"] = True
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=result_body)),
                                base_url="http://localhost") as client:
        result = await m.collect_task(client, task, model="test", observe=observe, timeout_s=1)
    assert result["outcome"] != "completed"
    assert len(result["rounds"]) == 1


async def test_changed_generation_invalidates_completed_response() -> None:
    observations = iter([{"pid": 1}, {"pid": 2}])
    async def changed() -> dict:
        return next(observations)
    task = case()
    task["tool_replies"] = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json=response({"content": "Answer"}))),
        base_url="http://localhost") as client:
        result = await m.collect_task(client, task, model="test", observe=changed, timeout_s=1)
    assert result["outcome"] == "identity_changed"


async def test_total_deadline_covers_all_tool_rounds() -> None:
    sent = []
    async def serve(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        await asyncio.sleep(.03)
        return httpx.Response(200, json=response({"tool_calls": [call()]}, "tool_calls")
                              if len(sent) == 1 else response({"content": "7"}))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=.05)
    assert result["outcome"] == "timeout"
    assert len(result["rounds"]) == 1


async def test_duplicate_tool_calls_are_refused() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json=response({"tool_calls": [call(), call()]}, "tool_calls"))),
        base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "protocol_error"
    assert len(result["rounds"]) == 1


async def test_non_json_refusal_retains_status_and_body_digest() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(503, text="temporary refusal")),
        base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "refused"
    assert result["rounds"][0]["http_status"] == 503
    assert len(result["rounds"][0]["response_sha256"]) == 64


async def test_identity_failure_prevents_inference() -> None:
    async def unknown() -> dict:
        raise m.IdentityError("not ready")
    def serve(request: httpx.Request) -> httpx.Response:
        raise AssertionError("inference must not start")
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=unknown, timeout_s=1)
    assert result["outcome"] == "identity_error" and result["rounds"] == []


def test_cli_preserves_restoration_reserve_and_exclusive_private_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    config = tmp_path / "config.json"
    config.write_text(json.dumps({
        "base_url": "http://localhost", "api_key": "test-key", "model": "test",
        "deadline": 0, "request_timeout_s": 180,
        "expected_identity": {"state": "ready", "profile": "test", "fingerprint": "test",
                              "max_context": 32768, "processes": [{"pid": 12}]},
        "status_argv": ["/nonexistent/splash", "status", "--json"],
    }))
    config.chmod(0o600)
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps([case()]))
    output = tmp_path / "capture.jsonl"
    monkeypatch.setattr(sys, "argv", ["tasks", "--config", str(config), "--suite", str(suite),
                                    "--output", str(output)])
    assert m.main() == 1
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert rows[-1]["reason"] == "restoration_reserve"
    assert output.stat().st_mode & 0o777 == 0o600
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        m.main()
    assert output.read_bytes() == before


def calculator_case() -> dict:
    task = case()
    task["body"]["tools"][0]["function"].update(
        name="calculator", parameters={"type": "object", "properties": {
            "expression": {"type": "string"}}, "required": ["expression"],
            "additionalProperties": False},
    )
    task["tool_replies"] = [{"expression": "137 * 29", "result": 3973}]
    return task


@pytest.mark.parametrize("expression", ["137*29", " 137 * 29 ", "(137 * 29)"])
async def test_calculator_formatting_preserves_frozen_reply(expression: str) -> None:
    task = calculator_case()
    original = copy.deepcopy(task)
    sent = []
    def serve(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if len(sent) == 1:
            return httpx.Response(200, json=response({"tool_calls": [
                call(json.dumps({"expression": expression}), "calculator")
            ]}, "tool_calls"))
        assert json.loads(body["messages"][-1]["content"]) == task["tool_replies"][0]
        return httpx.Response(200, json=response({"content": "3973"}))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, task, model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "completed" and task == original
    assert json.loads(result["rounds"][0]["response"]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])["expression"] == expression


@pytest.mark.parametrize("expression", ["137*30", "3973/29", "1 37*29", "137**29", "__import__('os').getpid()", 3973])
async def test_calculator_never_invents_an_unprovided_operation(expression: object) -> None:
    sent = []
    def serve(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=response({"tool_calls": [
            call(json.dumps({"expression": expression}), "calculator")
        ]}, "tool_calls"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, calculator_case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "protocol_error" and len(sent) == 1


async def test_equivalent_calculator_calls_are_still_duplicates() -> None:
    sent = []
    def serve(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        tool = call(json.dumps({"expression": "137 * 29" if len(sent) == 1 else "137*29"}), "calculator")
        tool["id"] = f"call-{len(sent)}"
        return httpx.Response(200, json=response({"tool_calls": [tool]}, "tool_calls"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve), base_url="http://localhost") as client:
        result = await m.collect_task(client, calculator_case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "protocol_error" and len(sent) == 2


async def test_other_tool_arguments_keep_exact_string_matching() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json=response({"tool_calls": [call('{"id":" item-a "}')]}, "tool_calls")
    )), base_url="http://localhost") as client:
        result = await m.collect_task(client, case(), model="test", observe=observe, timeout_s=1)
    assert result["outcome"] == "protocol_error" and len(result["rounds"]) == 1
