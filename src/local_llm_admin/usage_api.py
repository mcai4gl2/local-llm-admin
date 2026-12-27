"""Authenticated, local-only usage reports and bounded maintenance."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query

from .config import Settings
from .engine_telemetry import EngineTelemetryStore
from .engines import ComfyClient
from .gateway_timeline import GatewayTimeline
from .image_jobs import history_images
from .jobs import ops_tz
from .performance_store import PerformanceStore
from .usage_calendar import validate_range
from .usage_store import UsageStore, model_label

log = logging.getLogger("local_llm_admin")


def job_state(entry: dict[str, Any] | None) -> str:
    if not entry:
        return "pending"
    status = entry.get("status") or {}
    if isinstance(status, dict):
        if status.get("status_str") == "error":
            return "error"
        if status.get("completed") or status.get("status_str") == "success":
            return "done"
    return "done" if history_images(entry) else "pending"


def job_times(entry: dict[str, Any] | None) -> tuple[float | None, float | None]:
    """Comfy status messages use epoch milliseconds. Ignore all payload content."""
    status = (entry or {}).get("status")
    messages = status.get("messages") if isinstance(status, dict) else None
    start = end = None
    if isinstance(messages, list):
        for event in messages:
            if not isinstance(event, list) or len(event) != 2 or not isinstance(event[1], dict):
                continue
            ts = event[1].get("timestamp")
            if type(ts) is not int or not 10**12 <= ts < 10**13:
                continue
            if event[0] == "execution_start":
                start = ts / 1000
            elif event[0] in ("execution_success", "execution_error", "execution_interrupted"):
                end = ts / 1000
    return start, end


async def poll_images(store: UsageStore, comfy: ComfyClient, now: float) -> None:
    for job in await asyncio.to_thread(store.pending_images, now):
        entry = await comfy.prompt_history(job, timeout_s=2)
        state = job_state(entry)
        if state != "pending":
            await asyncio.to_thread(store.image_finish, job, state, time.time(), *job_times(entry))


async def maintain(
    store: UsageStore, timeline: GatewayTimeline, settings: Settings, comfy: ComfyClient
) -> None:
    """Import before pruning. Never let a temporary read/write error kill the task."""
    next_prune = 0.0
    imported = False
    while True:
        try:
            if not imported:
                result = await asyncio.to_thread(store.backfill, offset=settings.operations_offset)
                imported = result["cursor"] >= result["cutover"]
            now = time.time()
            if imported and now >= next_prune:
                await asyncio.to_thread(
                    store.prune, now, settings.usage_detail_days, settings.usage_aggregate_days
                )
                await asyncio.to_thread(
                    timeline.prune,
                    now=now,
                    retention_days=settings.inference_timeline_retention_days,
                )
                next_prune = now + 60
            await asyncio.to_thread(timeline.checkpoint)
            await poll_images(store, comfy, now)
        except (sqlite3.Error, ValueError, OSError):
            log.warning("Usage maintenance unavailable, retrying")
            await asyncio.sleep(10)
        await asyncio.sleep(10 if imported else 0.1)


def usage_router(
    settings: Settings,
    store: UsageStore,
    timeline: GatewayTimeline,
    perf: PerformanceStore,
    telemetry: EngineTelemetryStore,
) -> APIRouter:
    router = APIRouter(prefix="/api/usage/local")

    def bounds(frm: str | None, to: str | None) -> tuple[float, float]:
        tz = ops_tz(settings.operations_offset)
        try:
            start, end = validate_range(frm, to, datetime.now(tz).date())
            return (
                datetime.combine(start, datetime.min.time(), tz).timestamp(),
                datetime.combine(end + timedelta(days=1), datetime.min.time(), tz).timestamp(),
            )
        except (ValueError, OverflowError, OSError) as exc:
            raise HTTPException(400, "Invalid calendar range (maximum 90 days)") from exc

    @router.get("/health")
    def health() -> dict[str, Any]:
        live = timeline.health()
        try:
            persistent = store.health()
        except sqlite3.Error:
            return {**live, "available": False}
        return {
            **live,
            **persistent,
            "available": True,
            "population": "Shared gateway and instrumented local admin calls",
            "detail_days": min(settings.usage_detail_days, settings.usage_aggregate_days),
            "aggregate_days": settings.usage_aggregate_days,
            "gateway_enabled": bool(settings.inference_api_key.get_secret_value()),
        }

    @router.get("/services")
    def services(
        frm: str | None = Query(None, alias="from"), to: str | None = None
    ) -> dict[str, Any]:
        lo, hi = bounds(frm, to)
        return {
            "services": store.services(lo, hi),
            "enabled": {
                "decision": settings.decision_enabled,
                "tts": settings.tts_enabled,
                "embeddings": settings.embed_enabled,
                "ocr": settings.ocr_enabled,
            },
            "retention_days": settings.observability_retention_days,
            "image_retention_days": min(settings.usage_detail_days, settings.usage_aggregate_days),
            "as_of": time.time(),
        }

    @router.get("/native")
    def native(
        frm: str | None = Query(None, alias="from"), to: str | None = None
    ) -> dict[str, Any]:
        lo, hi = bounds(frm, to)
        result = {}
        for engine, source in (("mlx", "mlx-perf"), ("strata", "strata")):
            evidence = perf.tokens(
                lo, hi, tz_offset_min=settings.operations_offset, group="model", source=source
            )
            observed = store.report(lo, hi, settings.operations_offset, backend=engine)
            result[engine] = {
                "last_ingest": perf.last_ingest(source),
                "execution": evidence["totals"],
                "tracked": observed["totals"],
                "models": [
                    {**row, "model": model_label(row.get("model"))} for row in evidence["rows"][:20]
                ],
                "truncated": len(evidence["rows"]) > 20 or len(observed["groups"]["model"]) > 20,
                "tracked_models": observed["groups"]["model"],
            }
        coverage = telemetry.coverage(
            settings.splash_enabled, now=time.time(), stale_s=settings.splash_poll_interval_s * 3
        )
        result["splash"] = {
            key: coverage[key] for key in ("stale", "last_poll", "epoch", "final_capture")
        } | {"gap_count": len(coverage["gaps"])}
        return result

    @router.get("/{view}")
    def report(
        view: Literal["summary", "breakdown"],
        frm: str | None = Query(None, alias="from"),
        to: str | None = None,
        include_quality: bool = True,
        backend: Literal["mlx", "strata", "glimmer", "splash", "unknown"] | None = None,
        origin: Literal["chat", "gateway", "benchmark", "eval", "compatibility", "judge"]
        | None = None,
        model: str | None = Query(None, max_length=200),
    ) -> dict[str, Any]:
        lo, hi = bounds(frm, to)
        data = store.report(
            lo,
            hi,
            settings.operations_offset,
            include_quality=include_quality,
            backend=backend,
            origin=origin,
            model=model,
        )
        # The default page uses a single snapshot across totals, groups and heatmap.
        if view == "breakdown":
            return {key: data[key] for key in ("as_of", "groups", "heatmap", "totals")}
        return data

    return router
