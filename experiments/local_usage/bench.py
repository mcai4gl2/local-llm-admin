"""Compare two gateway writers on identical simulated SSE, with no network or model."""

from __future__ import annotations

import asyncio
import importlib.util
import queue
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx

from local_llm_admin import gateway_timeline as current
from local_llm_admin import inference_gateway as gateway
from local_llm_admin.backend_types import InferenceDescriptor
from local_llm_admin.chat import ChatTarget
from local_llm_admin.config import Settings
from local_llm_admin.usage_store import UsageStore

FIRST = b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
LAST = b'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":1}}\n\ndata: [DONE]\n\n'


class Stream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        await asyncio.sleep(0.01)
        yield FIRST
        await asyncio.sleep(0.01)
        yield LAST


async def measure(module: Any, path: Path, parallel: int) -> None:
    timeline = module.GatewayTimeline(path)
    base = path.stat().st_size
    registry = SimpleNamespace(
        resolve_inference=AsyncMock(
            return_value=InferenceDescriptor(
                ChatTarget("http://native.test", "example"),
                identity={"engine": "mlx", "model": "example"},
            )
        )
    )
    app = gateway.create_inference_app(
        Settings(inference_api_key="example", inference_max_inflight_mlx=4),
        registry,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, stream=Stream(), headers={"content-type": "text/event-stream"}
            )
        ),
        timeline=timeline,
    )

    async def one() -> float:
        start = time.perf_counter()
        response = await client.post("/completions", json={"model": "local-model", "stream": True})
        assert response.status_code == 200 and b"[DONE]" in response.content
        return 1000 * (time.perf_counter() - start)

    durations = []
    with patch.object(gateway, "RequestTrace", module.RequestTrace):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://gateway.test",
            headers={"Authorization": "Bearer example"},
        ) as client:
            for _ in range(32 // parallel):
                durations.extend(await asyncio.gather(*(one() for _ in range(parallel))))
            cancelled = asyncio.create_task(one())
            await asyncio.sleep(0.015)
            cancelled.cancel()
            assert isinstance(
                (await asyncio.gather(cancelled, return_exceptions=True))[0], asyncio.CancelledError
            )
            assert timeline.flush(15)
            h = timeline.health()
            assert h["dropped_writes"] == h["failed_writes"] == 0
            rows = timeline.list_requests(0, 9999999999)["requests"]
            assert len(rows) == 33 and sum(r["outcome"] == "completed" for r in rows) == 32
            first = median(
                1000 * r["time_to_first_event_s"]
                for r in rows
                if r["time_to_first_event_s"] is not None
            )
            growth = path.stat().st_size - base
            query = []
            if module is current:
                store = UsageStore(path)
                end = (int(time.time()) // 86400 + 1) * 86400
                for _ in range(10):
                    start = time.perf_counter()
                    t = store.report(end - 90 * 86400, end, 0)["totals"]
                    query.append(1000 * (time.perf_counter() - start))
                    assert t["requests"] == 33 and t["measured"] == 32 and t["running"] == 0
            with patch.object(timeline._queue, "put_nowait", side_effect=queue.Full):
                latency = await one()
                drops = timeline.health()["dropped_writes"]
                assert drops > 0
            print(
                module.__name__.split(".")[-1],
                parallel,
                *[
                    round(x, 2)
                    for x in (
                        first,
                        median(durations),
                        growth / 1024,
                        median(query) if query else 0,
                        latency,
                        drops,
                    )
                ],
                rows[0]["outcome"],
                flush=True,
            )
    timeline.close()


async def main() -> None:
    spec = importlib.util.spec_from_file_location("local_llm_admin.baseline", sys.argv[1])
    assert spec and spec.loader
    before = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(before)
    print(
        "writer concurrency first_ms total_ms growth_KiB report_ms saturated_ms forced_drops cancellation"
    )
    for i in range(3):
        for parallel in (1, 4):
            for module in (before, current) if i % 2 == 0 else (current, before):
                with tempfile.TemporaryDirectory() as tmp:
                    await measure(module, Path(tmp) / "test.sqlite", parallel)


if __name__ == "__main__":
    asyncio.run(main())
