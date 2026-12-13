#!/usr/bin/env python3
"""Capture private task transcripts from an already approved running candidate.

Only frozen fixture tool replies are supplied; model-generated tools are never executed.
Completed transport is distinct from rubric acceptance. No engine lifecycle operations.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import hashlib
import json
import math
import os
import subprocess
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

Observer = Callable[[], Awaitable[dict[str, Any]]]


class IdentityError(ValueError):
    """The expected owning identity is no longer ready."""


def clone(value: Any) -> Any:
    return json.loads(json.dumps(value))


def fixture_argument_key(name: str, arguments: dict[str, Any]) -> str:
    """Match a frozen integer product structurally; never evaluate model input."""
    expression = arguments.get("expression")
    if (
        name == "calculator" and set(arguments) == {"expression"}
        and isinstance(expression, str) and 0 < len(expression) <= 256
        and all(char in "0123456789*() \t\r\n" for char in expression)
    ):
        try:
            tree = ast.parse(expression.strip(), mode="eval").body
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        if (
            isinstance(tree, ast.BinOp) and isinstance(tree.op, ast.Mult)
            and isinstance(tree.left, ast.Constant) and type(tree.left.value) is int
            and isinstance(tree.right, ast.Constant) and type(tree.right.value) is int
        ):
            return json.dumps(["integer_product", tree.left.value, tree.right.value])
    return json.dumps(["literal", arguments], sort_keys=True)


def usage_complete(document: dict[str, Any], cap: int) -> bool:
    usage = document.get("usage")
    return (
        isinstance(usage, dict)
        and type(usage.get("prompt_tokens")) is int and usage["prompt_tokens"] > 0
        and type(usage.get("completion_tokens")) is int
        and 0 < usage["completion_tokens"] <= cap
    )


async def collect_task(
    client: httpx.AsyncClient, case: dict[str, Any], *, model: str,
    observe: Observer, timeout_s: float,
) -> dict[str, Any]:
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("task timeout must be finite and positive")
    result: dict[str, Any] = {
        "id": case["id"], "outcome": "partial", "rounds": [], "output_review": "pending",
        "started_at": time.time(), "identity_before": None, "identity_after": None,
    }
    body = clone(case["body"])
    body.update(model=model, stream=False)
    start = time.monotonic()
    seen: set[str] = set()
    call_ids: set[str] = set()
    try:
        async with asyncio.timeout(timeout_s):
            result["identity_before"] = await observe()
            for _ in range(4):
                sent = clone(body)
                response = await client.post("/v1/chat/completions", json=sent, timeout=timeout_s)
                try:
                    document = response.json()
                except ValueError:
                    document = None
                result["rounds"].append({
                    "at": time.time(), "elapsed_s": time.monotonic() - start,
                    "http_status": response.status_code, "request": sent, "response": document,
                    "response_sha256": hashlib.sha256(response.content).hexdigest(),
                })
                if response.status_code != 200:
                    result["outcome"] = "refused"
                    break
                if not isinstance(document, dict):
                    raise ValueError("invalid response document")
                if not usage_complete(document, body["max_tokens"]):
                    result["outcome"] = "incomplete_usage"
                    break
                choices = document.get("choices")
                if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                    raise ValueError("ambiguous choices")
                choice = choices[0]
                message = choice.get("message")
                if not isinstance(message, dict) or message.get("role") != "assistant":
                    raise ValueError("invalid assistant message")
                calls = message.get("tool_calls") or []
                if not isinstance(calls, list):
                    raise ValueError("invalid tool calls")
                finish = choice.get("finish_reason")
                if not calls:
                    if finish == "length":
                        result["outcome"] = "truncated"
                    elif finish != "stop":
                        result["outcome"] = "protocol_error"
                    elif len(seen) != len(case.get("tool_replies", [])):
                        result["outcome"] = "missing_tool_calls"
                    elif not isinstance(message.get("content"), str) or not message["content"].strip():
                        result["outcome"] = "empty_answer"
                    else:
                        result["outcome"] = "completed"
                    break
                if finish != "tool_calls":
                    raise ValueError("tool call has inconsistent finish reason")
                definitions = {entry["function"]["name"]: entry["function"]
                               for entry in body.get("tools", [])}
                replies = []
                for call in calls:
                    if not isinstance(call, dict) or call.get("type") != "function":
                        raise ValueError("invalid tool call")
                    call_id, function = call.get("id"), call.get("function")
                    if not isinstance(call_id, str) or not call_id or call_id in call_ids or not isinstance(function, dict):
                        raise ValueError("missing or duplicate call identity")
                    name = function.get("name")
                    if not isinstance(name, str) or name not in definitions:
                        raise ValueError("unexpected tool")
                    arguments = json.loads(function["arguments"])
                    required = definitions[name]["parameters"]["required"]
                    if not isinstance(arguments, dict) or sorted(arguments) != sorted(required):
                        raise ValueError("unexpected argument fields")
                    key = fixture_argument_key(name, arguments)
                    matches = [reply for reply in case.get("tool_replies", [])
                               if fixture_argument_key(name, {k: reply.get(k) for k in arguments}) == key]
                    signature = json.dumps([name, key])
                    if len(matches) != 1 or signature in seen:
                        raise ValueError("unexpected or duplicate fixture request")
                    seen.add(signature)
                    call_ids.add(call_id)
                    replies.append({"role": "tool", "tool_call_id": call_id,
                                    "content": json.dumps(matches[0])})
                body["messages"].append(clone(message))
                body["messages"].extend(replies)
            else:
                result["outcome"] = "round_limit"
            result["identity_after"] = await observe()
            if result["identity_before"] != result["identity_after"]:
                result["outcome"] = "identity_changed"
    except TimeoutError:
        result["outcome"] = "timeout"
    except IdentityError:
        result["outcome"] = "identity_error"
    except httpx.HTTPError:
        result["outcome"] = "transport_error"
    except (ValueError, KeyError, TypeError):
        result["outcome"] = "protocol_error"
    result["elapsed_s"] = time.monotonic() - start
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--suite", type=Path, required=True, help="frozen task_suite JSON array")
    parser.add_argument("--output", type=Path, required=True, help="new private JSONL transcript")
    parser.add_argument("--case", action="append", default=[], help="explicit case IDs for a bounded batch")
    args = parser.parse_args()
    if args.config.is_symlink() or not args.config.is_file() or args.config.stat().st_mode & 0o777 != 0o600:
        parser.error("config must be a private mode-600 regular file")
    cfg = json.loads(args.config.read_text())
    suite_bytes = args.suite.read_bytes()
    cases = json.loads(suite_bytes)
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)) or not set(args.case) <= set(ids):
        parser.error("case IDs must be unique and present in the frozen suite")
    cases = [case for case in cases if not args.case or case["id"] in args.case]
    parsed = urlsplit(cfg["base_url"])
    if parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1") or parsed.username or parsed.password:
        parser.error("use an isolated loopback endpoint or reviewed SSH tunnel")
    timeout = cfg["request_timeout_s"]
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (timeout, cfg["deadline"])) or timeout <= 0:
        parser.error("finite deadline and positive total task timeout required")
    expected = cfg["expected_identity"]
    required = {"state", "profile", "fingerprint", "processes", "max_context"}
    if not isinstance(expected, dict) or not required <= expected.keys() or expected["state"] != "ready":
        parser.error("expected identity must include the verified ready profile and generations")
    argv = cfg["status_argv"]
    if not isinstance(argv, list) or len(argv) != 3 or argv[1:] != ["status", "--json"] or not Path(argv[0]).is_absolute():
        parser.error("status_argv must name the reviewed absolute owning wrapper and status --json")

    def status() -> dict[str, Any]:
        try:
            process = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=True)
            raw = json.loads(process.stdout)
            observed = {key: raw.get(key) for key in expected}
            if observed != expected:
                raise IdentityError("ready identity changed")
            return observed
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
            raise IdentityError("cannot verify ready identity") from None

    async def observe() -> dict[str, Any]:
        return await asyncio.to_thread(status)

    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        def emit(row: dict[str, Any]) -> None:
            output.write(json.dumps(row) + "\n")
            output.flush()
            os.fsync(output.fileno())

        async def batch() -> int:
            emit({"event": "task_batch_started", "at": time.time(),
                  "suite_sha256": hashlib.sha256(suite_bytes).hexdigest(),
                  "collector_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  "fixture_matching": "literal arguments or identical parsed integer multiplication",
                  "cases": [case["id"] for case in cases], "request_timeout_s": timeout})
            async with httpx.AsyncClient(
                base_url=cfg["base_url"], trust_env=False,
                headers={"Authorization": "Bearer " + cfg["api_key"]},
            ) as client:
                for case in cases:
                    if time.time() + timeout + 10 > cfg["deadline"] - 1200:
                        emit({"event": "task_batch_stopped", "reason": "restoration_reserve"})
                        return 1
                    result = await collect_task(client, case, model=cfg["model"], observe=observe, timeout_s=timeout)
                    emit({"event": "task_case", **result})
                    print(json.dumps({"id": result["id"], "outcome": result["outcome"]}), flush=True)
                    if result["outcome"] in ("timeout", "transport_error", "identity_error", "identity_changed", "protocol_error"):
                        emit({"event": "task_batch_stopped", "reason": "inspection_required"})
                        return 1
            emit({"event": "task_batch_finished", "at": time.time(), "output_review": "pending"})
            return 0
        return asyncio.run(batch())


if __name__ == "__main__":
    raise SystemExit(main())
