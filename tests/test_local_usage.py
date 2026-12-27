from __future__ import annotations

import sqlite3
import time
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from local_llm_admin.gateway_timeline import GatewayTimeline, RequestTrace
from local_llm_admin.storage import MIGRATIONS, migrate
from local_llm_admin.usage_store import UsageStore

DAY = 86400
NOW = int(time.time()) // DAY * DAY


def record(key: str, origin: str = "gateway", **changes: object) -> dict:
    return dict(
        {
            "request_id": key,
            "origin": origin,
            "route": "chat_completions",
            "started": NOW,
            "dispatched_at": NOW + 1,
            "resolved_model": "example",
            "backend": "mlx",
            "outcome": "completed",
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "cached_tokens": 40,
        },
        **changes,
    )


def test_worked_example_retry_pruning_and_calendar(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "test.sqlite")
    rows = [
        record("a"),
        record("b", "chat", prompt_tokens=30, completion_tokens=10, cached_tokens=None),
        record(
            "c",
            "benchmark",
            outcome="cancelled",
            prompt_tokens=None,
            completion_tokens=None,
            cached_tokens=None,
        ),
        record("d", outcome="rejected", dispatched_at=None),
    ]
    for row in rows + rows:
        store.record(row)
    result = store.report(NOW, NOW + DAY, 0)
    t = result["totals"]
    assert (t["requests"], t["rejected"], t["measured"], t["cancelled"]) == (3, 1, 2, 1)
    assert (t["input_tokens"], t["output_tokens"], t["cached_tokens"]) == (130, 30, 40)
    assert t["cache_input"] == 100 and t["cache_measured"] == 1
    assert len(result["series"]) == 24
    assert store.report(NOW, NOW + DAY, 0, include_quality=False)["totals"]["requests"] == 2
    assert store.report(NOW - DAY, NOW, 0)["totals"]["requests"] == 0
    store.prune(NOW + 100 * DAY, 90, 365)
    store.record(rows[0])
    assert store.report(NOW, NOW + DAY, 0)["totals"] == t
    store.prune(NOW + 400 * DAY, 90, 365)
    assert store.report(NOW, NOW + DAY, 0)["totals"]["requests"] == 0


def test_complete_partial_correction_and_unknown_dispatch(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "db")
    store.record(record("a", outcome="running", prompt_tokens=None, completion_tokens=None))
    store.record(record("a", completion_tokens=None, cached_tokens=101))
    store.record(record("a", outcome="running"))
    store.record(record("x", outcome="interrupted", dispatched_at=None))
    t = store.report(NOW, NOW + DAY, 0)["totals"]
    assert t["running"] == 0 and t["partial"] == 1 and t["unknown_dispatch"] == 1
    assert t["input_measured"] == 1 and t["output_measured"] == 0
    assert t["cache_measured"] == 0 and t["invalid"] == 1
    store.record(record("a", completion_tokens=0), correct=True)
    t = store.report(NOW, NOW + DAY, 0)["totals"]
    assert t["measured"] == t["requests"] == 1 and t["output_tokens"] == 0


def test_gateway_identity_cache_privacy_and_restart(tmp_path: Path) -> None:
    path = tmp_path / "db"
    timeline = GatewayTimeline(path)
    trace = RequestTrace(timeline, "r", "completions")
    trace.identity(
        SimpleNamespace(identity={"engine": "glimmer", "model": "/private/example"}), None
    )
    trace.mark("dispatched_at")
    assert timeline.flush()
    store = UsageStore(path)
    assert store.report(NOW, NOW + DAY, 0)["totals"]["running"] == 1
    for count in [20, 20]:
        trace.observe_usage(
            {
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": count,
                    "prompt_tokens_details": {"cached_tokens": 40},
                    "secret": "omit",
                }
            }
        )
    trace.terminal("completed", 200)
    trace.finalize()
    trace.finalize()
    timeline.close()
    result = store.report(NOW, NOW + DAY, 0)
    assert "omit" not in str(result) and "/private" not in str(result)
    assert result["groups"]["backend"][0]["name"] == "glimmer"
    assert result["totals"]["cached_tokens"] == 40
    assert result["totals"]["output_tokens"] == 20
    timeline = GatewayTimeline(path)
    timeline.begin(record("interrupted"))
    timeline.close()
    timeline = GatewayTimeline(path)
    assert store.report(NOW, NOW + DAY, 0)["totals"]["unknown_dispatch"] == 1
    timeline.close()


def test_v18_import_bounded_and_repeatable(tmp_path: Path) -> None:
    path = tmp_path / "db"
    with sqlite3.connect(path, isolation_level=None) as db:
        for step in MIGRATIONS[:18]:
            step(db)
        db.execute("PRAGMA user_version=18")
        for i in range(3):
            db.execute(
                "INSERT INTO gateway_requests(request_id,route,started,dispatched_at,outcome) VALUES (?,?,?,?,?)",
                (str(i), "chat_completions", NOW, NOW, "completed"),
            )
        migrate(db)
        MIGRATIONS[18](db)
    store = UsageStore(path)
    assert store.backfill(limit=2, dry_run=True)["eligible"] == 2
    assert store.report(NOW, NOW + DAY, 0)["totals"]["requests"] == 0
    assert store.backfill(limit=2)["imported"] == 2
    assert store.backfill(limit=2)["imported"] == 1
    assert store.backfill()["imported"] == 0
    assert store.report(NOW, NOW + DAY, 0)["totals"]["requests"] == 3


def test_services_and_image_poll_dedup(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "db")
    store.image_start("example-job", NOW)
    store.image_start("example-job", NOW)
    assert len(store.pending_images(NOW + 1)) == 1
    store.image_finish("example-job", "done", NOW + 5)
    store.image_finish("example-job", "done", NOW + 8)
    assert not store.pending_images(NOW + 9)
    with store._conn() as db:
        db.execute(
            "INSERT INTO service_requests(ts,service,model,capability,source,status,pages) VALUES(?, 'paddleocr-vl','ocr','ocr','admin-ui','ok',3)",
            (NOW,),
        )
    data = store.services(NOW, NOW + DAY)
    assert data["images"]["requests"] == 1 and data["images"]["elapsed_s"] == 5
    assert data["ocr"]["pages"] == 3


@pytest.mark.parametrize("origin", ["chat", "benchmark", "eval", "judge", "compatibility"])
async def test_internal_attempts_only_observed_usage(tmp_path: Path, origin: str) -> None:
    from local_llm_admin.usage_accounting import MeteredClient, measured_post, measured_stream

    path = tmp_path / "db"
    timeline = GatewayTimeline(path)

    def serve(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/stream":
            return httpx.Response(
                200, text='data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n'
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 0},
            },
        )

    async with MeteredClient(
        base_url="http://example.test", transport=httpx.MockTransport(serve)
    ) as client:
        client.meter(timeline, origin, {"engine": "mlx", "model": "example"})
        await client.get("/health")
        await measured_post(client, "/reply", json={})
        async with measured_stream(client, "/stream", {}) as (response, trace):
            async for line in response.aiter_lines():
                if line == "data: [DONE]":
                    trace.finished = True
    timeline.close()
    assert timeline.list_requests(0, NOW + DAY)["requests"] == []
    totals = UsageStore(path).report(NOW, NOW + DAY, 0)["totals"]
    assert totals["requests"] == 2 and totals["measured"] == 1 and totals["missing"] == 1


def test_neutral_offset_and_midnight(tmp_path: Path) -> None:
    from local_llm_admin.config import Settings

    assert Settings(litellm_timezone_offset_min=300).operations_offset == 300
    assert (
        Settings(ops_timezone_offset_min=0, litellm_timezone_offset_min=-480).operations_offset == 0
    )
    store = UsageStore(tmp_path / "db")
    start = NOW - 8 * 3600
    for i in (-1, 0, 1):
        store.record(record(str(i), started=start + i), offset=-480)
    result = store.report(start, start + DAY, -480)
    assert result["series"][0]["requests"] == 2
    assert sum(sum(row) for row in result["heatmap"]) == 2
    assert store.report(NOW - DAY, NOW + DAY, 0)["calendar_changed"]


async def test_image_recovery_after_restart(tmp_path: Path) -> None:
    from local_llm_admin.usage_api import poll_images

    path = tmp_path / "db"
    store = UsageStore(path)
    store.image_start("image-id", NOW)

    class Fake:
        async def prompt_history(self, job: str, timeout_s: float) -> dict:
            return {
                "status": {
                    "completed": True,
                    "messages": [
                        ["execution_start", {"timestamp": (NOW + 1) * 1000}],
                        ["execution_success", {"timestamp": (NOW + 2) * 1000}],
                    ],
                }
            }

    await poll_images(UsageStore(path), Fake(), NOW + 2)
    assert store.services(NOW, NOW + DAY)["images"]["completed"] == 1
    assert store.services(NOW, NOW + DAY)["images"]["execution_s"] == 1
    assert store.services(NOW, NOW + DAY)["images"]["queue_s"] == 1


def test_backfill_preview_and_snapshot_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_llm_admin import storage
    from local_llm_admin.db_snapshot import backup, restore
    from local_llm_admin.usage_backfill import preview

    db, snapshot = tmp_path / "db", tmp_path / "snapshot"
    with sqlite3.connect(db, isolation_level=None) as c:
        for step in MIGRATIONS[:18]:
            step(c)
        c.execute("PRAGMA user_version=18")
        c.execute(
            "INSERT INTO gateway_requests(request_id,route,started,dispatched_at,outcome) VALUES('r','completions',?,?, 'completed')",
            (NOW, NOW),
        )
    assert preview(db)["pending"] == 1
    assert backup(db, snapshot) == 18
    original = MIGRATIONS[18]

    def broken(c: sqlite3.Connection) -> None:
        original(c)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(storage, "MIGRATIONS", [*MIGRATIONS[:18], broken])
    with pytest.raises(RuntimeError, match="interrupted"):
        UsageStore(db)
    monkeypatch.undo()
    store = UsageStore(db)
    store.backfill()
    assert preview(db)["pending"] == 0
    restore(snapshot, db, expected_version=18, preserve=tmp_path / "preserved")
    assert preview(db)["pending"] == 1 and preview(tmp_path / "preserved")["pending"] == 0


def test_durable_writer_gap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from queue import Full

    path = tmp_path / "db"
    writer = GatewayTimeline(path)

    def full(_: object) -> None:
        raise Full

    with monkeypatch.context() as m:
        m.setattr(writer._queue, "put_nowait", full)
        writer.local(record("dropped"))
    writer.close()
    writer = GatewayTimeline(path)
    health = UsageStore(path).health()
    assert health["losses"] == 1
    assert any(row["reason"] == "write_loss" for row in health["gaps"])
    writer.close()


def test_bounded_models_identity_and_unknown_cache(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "db")
    for index in range(24):
        store.record(
            record(
                str(index),
                resolved_model=f"sample-{index}",
                backend="glimmer",
                completion_tokens=False,
                cached_tokens=None,
            )
        )
    data = store.report(NOW, NOW + DAY, 0, backend="glimmer")
    assert len(data["groups"]["model"]) == 21
    assert data["groups"]["model"][-1]["requests"] == 4
    assert data["totals"]["invalid"] == 24
    assert store.report(NOW, NOW + DAY, 0, model="sample-1")["totals"]["requests"] == 1


async def test_cancel_timeout_and_failure_capture(tmp_path: Path) -> None:
    import asyncio

    from local_llm_admin.usage_accounting import MeteredClient, measured_post

    path = tmp_path / "db"
    writer = GatewayTimeline(path)

    async def serve(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/deadline":
            await asyncio.sleep(1)
        if req.url.path == "/cancel":
            raise asyncio.CancelledError
        if req.url.path == "/timeout":
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(500, json={"usage": {"prompt_tokens": 2}})

    async with MeteredClient(
        base_url="http://example.test", transport=httpx.MockTransport(serve)
    ) as client:
        client.meter(writer, "eval", {"engine": "strata", "model": "example"})
        with pytest.raises(asyncio.CancelledError):
            await measured_post(client, "/cancel")
        with pytest.raises(httpx.ReadTimeout):
            await measured_post(client, "/timeout")
        await measured_post(client, "/error")
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01) as budget:
                await measured_post(client, "/deadline", budget=budget)
    writer.close()
    result = UsageStore(path).report(NOW, NOW + DAY, 0)
    assert all(result["totals"][k] == 1 for k in ("cancelled", "upstream_error", "partial"))
    assert result["totals"]["timeout"] == 2


@pytest.mark.parametrize("engine", ["mlx", "strata", "splash", "glimmer"])
@pytest.mark.parametrize("stream", [False, True])
async def test_gateway_capabilities(tmp_path: Path, engine: str, stream: bool) -> None:
    import json

    from local_llm_admin.backend_types import InferenceDescriptor
    from local_llm_admin.chat import ChatTarget

    from .test_gateway_timeline import AUTH, _gateway

    path = tmp_path / "db"
    usage = {
        "prompt_tokens": 3,
        "completion_tokens": 1,
        "prompt_tokens_details": {"cached_tokens": 0},
    }
    chunk = {"choices": [{"delta": {"tool_calls": [{"id": "private"}]}}], "usage": usage}

    def serve(request: httpx.Request) -> httpx.Response:
        if stream:
            frame = b"data: " + json.dumps(chunk).encode() + b"\n\n"
            return httpx.Response(
                200,
                content=frame + frame + b"data: [DONE]\n\n",
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(200, json=chunk)

    descriptor = InferenceDescriptor(
        ChatTarget("http://example.test", "example"),
        identity={"engine": engine, "model": "example"},
    )
    app, timeline, _ = _gateway(path, serve, descriptor=descriptor)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://gateway.test"
    ) as client:
        response = await client.post(
            "/chat/completions", headers=AUTH, json={"model": "local-model", "stream": stream}
        )
        assert response.status_code == 200
    timeline.close()
    row = UsageStore(path).report(NOW, NOW + DAY, 0, backend=engine)["totals"]
    assert row["completed"] == row["output_tokens"] == row["cache_measured"] == 1
    assert row["input_tokens"] == 3 and not row["invalid"]


def test_bad_usage_and_conflicting_cache_are_flagged() -> None:
    trace = RequestTrace(None, "id", "completions")
    trace.observe_usage(
        {"usage": {"prompt_tokens": 3, "prompt_tokens_details": {"cached_tokens": 2}}}
    )
    trace.observe_usage(
        {"usage": {"prompt_tokens": 3, "prompt_tokens_details": {"cached_tokens": 1}}}
    )
    assert trace.row["usage_invalid"] and trace.row["cached_tokens"] == 1
    for bad in (
        False,
        {},
        {"completion_tokens": True},
        {"prompt_tokens": -1},
        {"prompt_tokens_details": "bad"},
    ):
        trace = RequestTrace(None, "id", "completions")
        trace.observe_usage({"usage": bad})
        assert trace.row.get("usage_invalid") and trace.row.get("completion_tokens") is None


async def test_chat_display_fallback_and_disconnect(tmp_path: Path) -> None:
    from local_llm_admin.chat import ChatRequest, stream_chat
    from local_llm_admin.config import Settings

    path = tmp_path / "db"
    writer = GatewayTimeline(path)

    def serve(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
        )

    def chat() -> AsyncIterator[str]:
        return stream_chat(
            Settings(),
            ChatRequest.model_validate({"messages": [{"role": "user", "content": "example"}]}),
            transport=httpx.MockTransport(serve),
            timeline=writer,
        )

    output = [x async for x in chat()]
    assert '"completion_tokens":1' in output[-1].replace(" ", "")
    stream = chat()
    await anext(stream)
    await stream.aclose()
    writer.close()
    row = UsageStore(path).report(NOW, NOW + DAY, 0, origin="chat")["totals"]
    assert row["disconnected"] == row["completed"] == 1 and row["missing"] == 2


async def test_local_judge_retries_external_excluded(tmp_path: Path) -> None:
    from local_llm_admin.usage_accounting import MeteredClient

    from .test_eval_judge import EXTERNAL, LOCAL, MSGS, _verdict, judge_one

    path = tmp_path / "db"
    writer = GatewayTimeline(path)
    for target in (LOCAL, EXTERNAL):
        replies = iter([_verdict("retry"), _verdict('{"score": 2,"reason":"ok"}')])
        async with MeteredClient(
            base_url=target.base_url,
            transport=httpx.MockTransport(lambda _, replies=replies: next(replies)),
        ) as client:
            client.meter(writer, "judge", {"engine": "mlx", "model": "example"})
            await judge_one(
                client, target, MSGS, scale=5, until=time.monotonic() + 60, deadline_s=2
            )
    writer.close()
    row = UsageStore(path).report(NOW, NOW + DAY, 0, origin="judge")["totals"]
    assert row["requests"] == row["completed"] == 2


async def test_streaming_http_refusal_reports_available_usage(tmp_path: Path) -> None:
    from local_llm_admin.usage_accounting import MeteredClient, measured_stream

    class Refusal(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'{"usage":{"prompt_tokens":7,"completion_tokens":0}}'

    path = tmp_path / "db"
    writer = GatewayTimeline(path)
    async with MeteredClient(
        base_url="http://example.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(400, stream=Refusal())),
    ) as http:
        http.meter(writer, "compatibility", {"engine": "mlx", "model": "example"})
        async with measured_stream(http, "/stream", {}) as (resp, _):
            assert resp.status_code == 400
            await resp.aread()
    writer.close()
    result = UsageStore(path).report(NOW, NOW + DAY, 0)["totals"]
    assert result["upstream_error"] == result["measured"] == 1


def test_calendar_preserves_model_names_and_recorded_offset(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "db")
    store.record(record("a", resolved_model="org-a/example", outcome="running"))
    store.record(record("a", resolved_model="org-a/example"), offset=-480)
    store.record(record("b", resolved_model="org-b/example"))
    result = store.report(NOW, NOW + DAY, 0, model="org-a/example")
    assert result["totals"]["requests"] == 1 and not result["calendar_changed"]


def test_import_command_preview_and_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json
    import sys

    from local_llm_admin.usage_backfill import main

    path = tmp_path / "db"
    store = UsageStore(path)
    with store._conn() as db:
        db.execute(
            "INSERT INTO gateway_requests(request_id,route,started,dispatched_at,outcome)"
            " VALUES('abc','completions',?,?, 'completed')",
            (NOW, NOW),
        )
    argv = ["usage_backfill", "--database", str(path)]
    monkeypatch.setattr(sys, "argv", argv)
    main()
    assert json.loads(capsys.readouterr().out)["pending"] == 1
    argv.append("--apply")
    with pytest.raises(SystemExit):
        main()
    argv.extend(["--offset", "0", "--batch", "1"])
    main()
    assert json.loads(capsys.readouterr().out)["imported"] == 1
    main()
    assert json.loads(capsys.readouterr().out)["imported"] == 0


async def test_live_health_if_database_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI

    from local_llm_admin.config import Settings
    from local_llm_admin.engine_telemetry import EngineTelemetryStore
    from local_llm_admin.performance_store import PerformanceStore
    from local_llm_admin.usage_api import usage_router

    path = tmp_path / "db"
    store = UsageStore(path)
    writer = GatewayTimeline(path)

    def unavailable() -> dict:
        raise sqlite3.OperationalError("private")

    monkeypatch.setattr(store, "health", unavailable)
    app = FastAPI()
    app.include_router(
        usage_router(Settings(), store, writer, PerformanceStore(path), EngineTelemetryStore(path))
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://example.test"
    ) as http:
        response = await http.get("/api/usage/local/health")
    writer.close()
    assert response.status_code == 200 and "private" not in response.text
    assert not response.json()["available"] and response.json()["pending_writes"] == 0
