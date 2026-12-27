"""Meter actual admin dispatches, using only the response fields already parsed."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from typing import Any

import httpx

from .gateway_timeline import GatewayTimeline, RequestTrace


class MeteredClient(httpx.AsyncClient):
    """Only local dispatch clients opt in. External judges use plain httpx."""

    timeline: GatewayTimeline | None = None
    origin: str
    identity: Mapping[str, Any]

    def meter(
        self, timeline: GatewayTimeline | None, origin: str, identity: Mapping[str, Any]
    ) -> None:
        self.timeline = timeline
        self.origin = origin
        self.identity = identity


class Attempt(RequestTrace):
    finished = False

    def observe(self, chunk: Any) -> None:
        if isinstance(chunk, dict):
            self.observe_document(chunk)
            choices = chunk.get("choices")
            if isinstance(choices, list) and any(
                isinstance(c, dict) and c.get("finish_reason") for c in choices
            ):
                self.finished = True


@contextmanager
def attempt(client: httpx.AsyncClient, budget: asyncio.Timeout | None = None) -> Iterator[Attempt]:
    trace = Attempt(None, uuid.uuid4().hex, "chat_completions")
    writer = None
    if isinstance(client, MeteredClient) and client.timeline:
        writer = client.timeline
        identity = client.identity
        trace.row.update(
            origin=client.origin,
            backend=identity.get("engine"),
            resolved_model=identity.get("model") or identity.get("reference"),
            profile_fingerprint=identity.get("profile_fingerprint"),
        )
        trace.mark("admitted_at")
        trace.mark("dispatched_at")
        writer.local(trace.row)
    try:
        yield trace
        outcome = "completed" if trace.finished and not trace.stream_error else "upstream_error"
    except (httpx.TimeoutException, TimeoutError):
        outcome = "timeout"
        raise
    except (GeneratorExit, asyncio.CancelledError):
        outcome = "disconnected" if trace.row.get("origin") == "chat" else "cancelled"
        if budget and budget.expired():
            outcome = "timeout"
        raise
    except BaseException:
        outcome = "upstream_error"
        raise
    finally:
        if writer:
            trace.row.update(outcome=outcome, ended_at=time.time())
            writer.local(trace.row)


def _observe_response(trace: Attempt, response: httpx.Response) -> None:
    try:
        doc = response.json()
    except (ValueError, RecursionError):
        return
    if isinstance(doc, dict):
        trace.observe_usage(doc)
        trace.finished = response.is_success and bool(doc.get("choices")) and not doc.get("error")


async def measured_post(
    client: httpx.AsyncClient, path: str, *, budget: asyncio.Timeout | None = None, **kwargs: Any
) -> httpx.Response:
    with attempt(client, budget) as trace:
        response = await client.post(path, **kwargs)
        _observe_response(trace, response)
        return response


@asynccontextmanager
async def measured_stream(
    client: httpx.AsyncClient,
    path: str,
    payload: dict[str, Any],
    *,
    budget: asyncio.Timeout | None = None,
) -> AsyncIterator[tuple[httpx.Response, Attempt]]:
    with attempt(client, budget) as trace:
        async with client.stream("POST", path, json=payload) as response:
            yield response, trace
            # A probe may already have read a refusal to classify it.
            # Never consume an unread error body on behalf of the meter.
            if not response.is_success and response.is_stream_consumed:
                try:
                    _observe_response(trace, response)
                except httpx.ResponseNotRead:
                    pass
