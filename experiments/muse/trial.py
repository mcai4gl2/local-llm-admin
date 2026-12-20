"""Paired coding trial for an already running, isolated loopback engine."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

import httpx

from experiments.qwen4.measure import measure
from experiments.qwen4.tasks import Observer, collect_task

SUITE = Path(__file__).parents[1] / "qwen4/task-suite-published-sampling.json"
REPEAT = ("code-3", "code-4", "code-6", "tools-3", "chat-5")
Row = dict[str, Any]


def schedule(engine: str) -> list[Row]:
    cases = json.loads(SUITE.read_bytes())
    if engine not in ("muse", "stock"):
        raise ValueError("unknown engine")
    if engine == "muse":
        for case in cases:
            body = case["body"]
            body["repeat_penalty"] = body.pop("repetition_penalty")
            # llama-server applies the budget at startup with --reasoning-budget.
            if body.pop("thinking_token_budget") != 4096:
                raise ValueError("unexpected reasoning budget")
    by_id = {case["id"]: case for case in cases}
    return cases + [by_id[key] for key in REPEAT] * 3


async def run_case(
    client: httpx.AsyncClient, case: Row, model: str, observe: Observer, context: int
) -> Row:
    row = await collect_task(client, case, model=model, observe=observe, timeout_s=300)
    row["inputs"] = []
    row["tokens"] = 0
    for turn in row["rounds"]:
        doc = turn["response"]
        usage = doc.get("usage") if isinstance(doc, dict) else None
        if not isinstance(usage, dict):
            continue
        count, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if type(count) is int and type(output) is int:
            row["inputs"].append(count)
            row["tokens"] += output
            if count + turn["request"]["max_tokens"] > context:
                row["outcome"] = "context_exceeded"
    return row


async def smoke(client: httpx.AsyncClient, model: str) -> Row:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": 'Return only the JSON object {"value":7}.'}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "probe",
                "strict": True,
                "schema": {
                    "type": "object",
                    "required": ["value"],
                    "additionalProperties": False,
                    "properties": {"value": {"type": "integer"}},
                },
            },
        },
        "reasoning_effort": "high",
    }
    answer: list[str] = []
    # Calibrate with the served template, then require matching usage and a complete stream.
    calibration = await measure(client, body, expected_tokens=1, output_cap=8192, timeout_s=300)
    count = calibration["prompt_tokens"]
    if type(count) is not int or not 0 < count <= 32768 - 8192:
        return {"passed": False, "reason": "missing or invalid usage"}
    result = await measure(
        client,
        body,
        expected_tokens=count,
        output_cap=8192,
        timeout_s=300,
        output_sink=lambda field, value: answer.append(value) if field == "content" else None,
    )
    try:
        parsed = json.loads("".join(answer))
    except ValueError:
        parsed = None
    return {
        "prompt_tokens": result["prompt_tokens"],
        "ttft_s": result["first_content_s"],
        "first_answer_s": result["first_answer_s"],
        "passed": (
            parsed == {"value": 7}
            and result["finish_reason"] == "stop"
            and result["first_content_s"] is not None
            and result["prompt_tokens"] is not None
            and result["outcome"] == "completed"
        ),
    }


def unsafe(levels: list[int], swap_growth_mib: float) -> bool:
    return (
        levels[-1] >= 4 or (len(levels) >= 3 and min(levels[-3:]) >= 2) or swap_growth_mib >= 2048
    )


LOCK = json.loads(Path(__file__).with_name("lock.json").read_bytes())


def verify(root: Path) -> None:
    for name, (size, digest) in {**LOCK["files"], LOCK["runtime"]: (None, LOCK["sha256"])}.items():
        path = root / name
        if size and path.stat().st_size != size:
            raise ValueError(f"wrong size for {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"wrong digest for {name}")


def command(root: Path, context: int) -> list[str]:
    if context not in (32768, 65536):
        raise ValueError("only the initial comparison windows are supported")
    target, draft = sorted(LOCK["files"])
    return [
        str(root / "llama-b13530/llama-server"),
        "-m",
        str(root / target),
        "--model-draft",
        str(root / draft),
        "--spec-type",
        "draft-dflash",
        "--spec-draft-n-max",
        "15",
        "-ngld",
        "999",
        "-ngl",
        "999",
        "-fa",
        "on",
        "--jinja",
        "--ctx-size",
        str(context),
        "--parallel",
        "1",
        "--no-context-shift",
        "--no-webui",
        "--host",
        "127.0.0.1",
        "--port",
        "18091",
        "--reasoning-budget",
        "4096",
        "--alias",
        "muse",
        "--api-key-file",
        str(root / "trial.key"),
    ]


def swap_mib(text: str) -> float:
    match = re.search(r"\bused\s*=\s*([0-9.]+)([KMG])", text)
    if not match:
        raise ValueError("cannot determine swap usage")
    return float(match[1]) * {"K": 1 / 1024, "M": 1, "G": 1024}[match[2]]


async def batch(
    client: httpx.AsyncClient,
    engine: str,
    model: str,
    observe: Observer,
    emit: Callable[[Row], None],
    *,
    start: int = 0,
) -> None:
    cases = schedule(engine)
    if not 0 <= start < len(cases):
        raise ValueError("invalid continuation index")
    deadline = time.monotonic() + 3600
    before = await observe()
    probe = await smoke(client, model)
    emit({"stage": "stream", **probe})
    if not probe["passed"] or before != await observe():
        raise RuntimeError("stream or identity check failed")
    check = await run_case(client, cases[8], model, observe, 32768)
    emit({"stage": "tool", **check})
    if (
        check["outcome"] != "completed"
        or "3973" not in (check["rounds"][-1]["response"]["choices"][0]["message"]["content"])
    ):
        raise RuntimeError("tool round-trip failed")
    for i, case in enumerate(cases[start:], start):
        if time.monotonic() + 330 > deadline:
            emit({"stage": "window_end", "next_index": i})
            raise RuntimeError("window exhausted before next task")
        row = await run_case(client, case, model, observe, 32768)
        emit({"stage": "suite" if i < 24 else "repeat", "index": i, **row})
        if row["outcome"] == "timeout":
            if engine != "muse":
                raise RuntimeError("stock timeout requires external cleanup")
            await asyncio.sleep(1)
            slots = (await client.get("/slots")).raise_for_status().json()
            if (
                not isinstance(slots, list)
                or len(slots) != 1
                or slots[0].get("is_processing") is not False
            ):
                raise RuntimeError("timed out and could not verify idle slot")
        if (
            row["outcome"]
            in {
                "identity_error",
                "identity_changed",
                "context_exceeded",
                "transport_error",
            }
            or before != await observe()
        ):
            raise RuntimeError("lost isolation, exceeded limits or transport interrupted")


async def guarded(
    work: Coroutine[Any, Any, None],
    sample: Callable[[], tuple[int, float, int]],
    emit: Callable[[Row], None],
) -> None:
    levels: list[int] = []
    baseline = None
    task = asyncio.create_task(work)
    try:
        while not task.done():
            level, swap, rss = await asyncio.to_thread(sample)
            if baseline is None:
                baseline = swap
            levels.append(level)
            emit({"at": time.time(), "pressure": level, "swap_mib": swap, "rss_kib": rss})
            if unsafe(levels, swap - baseline):
                raise RuntimeError("resource threshold exceeded")
            await asyncio.wait([task], timeout=2)
        await task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
