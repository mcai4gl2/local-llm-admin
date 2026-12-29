"""Paired native Qwen4 probes. Caller owns service lifecycle and the watchdog."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx


def guard(
    pressure: int,
    available: float,
    swap: list[int],
    gap: float,
    owner: int,
    remaining: float,
    used: float,
) -> None:
    if pressure != 1 or available < 6 or gap > 5 or remaining <= 0 or used > 34:
        raise RuntimeError("resource or deadline guard")
    if owner != 1:
        raise RuntimeError("owner changed")
    if len(swap) >= 4 and swap[-4] < swap[-3] < swap[-2] < swap[-1]:
        raise RuntimeError("rising swap")


@contextmanager
def recovery(restore: Callable[[], None]) -> Iterator[None]:
    try:
        yield
    finally:
        restore()


def budgets(tokens: int | None) -> tuple[int, int]:
    if type(tokens) is not int or not 0 < tokens < 262144:
        raise ValueError("missing or invalid token count")
    return 262144 - tokens, 262145 - tokens


def refused(status: int, text: str) -> bool:
    return status in (400, 413, 422) and "context_length_exceeded" in text.lower()


def prompt(size: int, i: int, warm: bool) -> str:
    block = " amber" * ((size - 128) // 2)
    symbol = "beta" if warm else "alpha"
    return (
        f"Case {size}-{i}. The first digit is 3.\n{block}\nThe middle digit is 8.\n"
        f"{block}\nThe last digit is 2. Edit this Python line: value = 0\n"
        f"Rename value to {symbol} and replace 0 with the three digits in order. "
        "Return only the edited line without fences."
    )


async def run(model: str, port: int, sizes: list[int]) -> None:
    from experiments.qwen4.measure import measure

    with open("manifest.json") as f:
        manifest = json.load(f)

    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}",
        trust_env=False,
        headers={"Authorization": "Bearer " + os.environ["TRIAL_KEY"]},
    ) as client:
        ids = (await client.get("/v1/models")).raise_for_status().json()["data"]
        if model not in {item["id"] for item in ids}:
            raise RuntimeError("missing model")
        for size in sizes:
            for i in range(5 if size in (4096, 32768) else 1):
                for warm in [False, True] if size in (4096, 32768) else [False]:
                    text = prompt(size, i, warm)
                    body = {
                        "model": model,
                        "messages": [{"role": "user", "content": text}],
                        "temperature": 0,
                        "chat_template_kwargs": {"enable_thinking": False},
                    }
                    answer: list[str] = []

                    def collect(field: str, value: str, dest: list[str] = answer) -> None:
                        if field == "content":
                            dest.append(value)

                    result = await measure(
                        client,
                        body,
                        expected_tokens=manifest[hashlib.sha256(text.encode()).hexdigest()][
                            "count"
                        ],
                        output_cap=128,
                        timeout_s=420,
                        output_sink=collect,
                    )
                    ok = matches("repeat" if warm else "first", "".join(answer), None)
                    print(
                        json.dumps(
                            dict(
                                result,
                                size=size,
                                i=i,
                                warm=warm,
                                correct=ok,
                                text_digest=hashlib.sha256(text.encode()).hexdigest(),
                            )
                        ),
                        flush=True,
                    )
                    if result["http_status"] != 200 or result["outcome"] in ("timeout", "error"):
                        raise RuntimeError("request failed")


def exact_json(content: str, expected: dict[str, str]) -> bool:
    def unique(pairs: list[tuple[str, str]]) -> dict[str, str]:
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate field")
        return dict(pairs)

    try:
        return json.loads(content, object_pairs_hook=unique) == expected
    except ValueError:
        return False


def matches(name: str, answer: str, expected: dict[str, str] | None) -> bool:
    if expected is not None:
        return exact_json(answer, expected)
    if name.isdigit() or name == "first":
        variable = "alpha"
    elif name in {"repeat", "changed", "uncached", "restart"}:
        variable = "beta"
    else:
        return answer.strip() == "READY"
    digits = "782" if name == "changed" else "382"
    return re.fullmatch(rf"{variable}[ \t]*=[ \t]*{digits}", answer.strip()) is not None


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], int(sys.argv[2]), list(map(int, sys.argv[3:]))))
