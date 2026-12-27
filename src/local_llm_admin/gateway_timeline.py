"""Bounded, metadata-only persistence for shared gateway requests."""

from __future__ import annotations

import queue
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Literal

from .storage import Database
from .usage_store import BACKENDS, meta, project, token

Outcome = Literal[
    "rejected",
    "completed",
    "upstream_error",
    "timeout",
    "disconnected",
    "interrupted",
]
TimestampField = Literal[
    "admitted_at",
    "dispatched_at",
    "headers_at",
    "first_event_at",
    "first_content_at",
]

FIELDS = (
    "request_id",
    "started",
    "route",
    "admitted_at",
    "dispatched_at",
    "headers_at",
    "first_event_at",
    "first_content_at",
    "ended_at",
    "requested_model",
    "backend",
    "time_to_headers_s",
    "time_to_first_event_s",
    "time_to_first_content_s",
    "elapsed_s",
    "resolved_model",
    "profile_fingerprint",
    "generation_fingerprint",
    "outcome",
    "http_status",
    "prompt_tokens",
    "completion_tokens",
    "usage_source",
    "usage_completeness",
    "cached_tokens",
    "usage_invalid",
)
BEGIN_FIELDS = ("request_id", "started", "route")
QueueItem = tuple[Literal["begin", "finish", "barrier", "local"], dict[str, Any] | threading.Event]


class GatewayTimeline(Database):
    """One FIFO writer. A full or failed queue cannot delay an inference request."""

    def __init__(self, path: Path, *, queue_size: int = 256, offset: int = 0) -> None:
        super().__init__(path)
        self.offset = offset
        self._queue: queue.Queue[QueueItem | None] = queue.Queue(maxsize=queue_size)
        self._counter_lock = threading.Lock()
        self._dropped = 0
        self._failed = 0
        with self._conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO gateway_timeline_meta (key,value) VALUES ('coverage_start',?)",
                (time.time(),),
            )
            self._coverage_start = float(
                conn.execute(
                    "SELECT value FROM gateway_timeline_meta WHERE key='coverage_start'"
                ).fetchone()[0]
            )
            conn.execute(
                "UPDATE gateway_requests SET outcome='interrupted', ended_at=NULL "
                "WHERE outcome='running'"
            )
            now = time.time()
            conn.execute("INSERT OR IGNORE INTO usage_meta VALUES ('coverage_start',?)", (now,))
            conn.execute(
                "INSERT OR IGNORE INTO usage_meta VALUES ('cutover',(SELECT COALESCE(MAX(id),0) FROM gateway_requests))"
            )
            previous = dict(conn.execute("SELECT key,value FROM usage_meta"))
            self._prior_losses = previous.get("losses", 0)
            if "heartbeat" in previous:
                meta(conn, "previous_stop", previous["heartbeat"])
                conn.execute(
                    "INSERT OR IGNORE INTO usage_gaps VALUES (?,?, 'restart')",
                    (previous["heartbeat"], now),
                )
            meta(conn, "restarted", now)
            for prior in conn.execute(
                "SELECT * FROM usage_attempts WHERE outcome='running'"
            ).fetchall():
                event = dict(prior)
                event.update(
                    outcome="interrupted",
                    resolved_model=event["model"],
                    profile_fingerprint=event["profile"],
                )
                project(conn, event, offset)
        self._worker = threading.Thread(target=self._run, name="gateway-timeline", daemon=True)
        self._worker.start()

    def _put(self, item: QueueItem) -> None:
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            with self._counter_lock:
                self._last_loss = time.time()
                self._dropped += 1

    def begin(self, row: dict[str, Any]) -> None:
        self._put(("begin", {key: row[key] for key in BEGIN_FIELDS}))

    def finish(self, row: dict[str, Any]) -> None:
        self._put(("finish", {key: row.get(key) for key in FIELDS}))

    def local(self, row: dict[str, Any]) -> None:
        self._put(("local", dict(row)))

    def heartbeat(self, conn: sqlite3.Connection) -> None:
        last = dict(conn.execute("SELECT key,value FROM usage_meta"))
        now = time.time()
        if now - last.get("heartbeat", now) > 45 and last["heartbeat"] >= last["restarted"]:
            conn.execute(
                "INSERT OR IGNORE INTO usage_gaps VALUES (?,?, 'writer_stale')",
                (last["heartbeat"], now),
            )
        meta(conn, "heartbeat", now)
        losses = self._prior_losses + self._dropped + self._failed
        meta(conn, "losses", losses)
        if self._dropped or self._failed:
            if self._last_loss > last.get("last_loss", 0):
                conn.execute(
                    "INSERT OR IGNORE INTO usage_gaps VALUES (?,?, 'write_loss')",
                    (last.get("heartbeat", self._last_loss), self._last_loss),
                )
                meta(conn, "last_loss", self._last_loss)

    def checkpoint(self) -> None:
        with self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self.heartbeat(conn)

    def _run(self) -> None:
        while (item := self._queue.get()) is not None:
            try:
                kind, value = item
                if kind == "barrier":
                    assert isinstance(value, threading.Event)
                    value.set()
                elif isinstance(value, dict):
                    with self._conn() as conn:
                        conn.execute("BEGIN IMMEDIATE")
                        if kind == "begin":
                            conn.execute(
                                "INSERT OR IGNORE INTO gateway_requests (request_id,started,route)"
                                " VALUES (?,?,?)",
                                tuple(value[key] for key in BEGIN_FIELDS),
                            )
                        elif kind == "finish":
                            columns = ",".join(FIELDS)
                            values = ",".join("?" for _ in FIELDS)
                            updates = ",".join(
                                f"{key}=excluded.{key}" for key in FIELDS if key != "request_id"
                            )
                            conn.execute(
                                f"INSERT INTO gateway_requests ({columns}) VALUES ({values}) "
                                f"ON CONFLICT(request_id) DO UPDATE SET {updates} "
                                "WHERE gateway_requests.outcome='running'",
                                tuple(value[key] for key in FIELDS),
                            )
                        project(conn, value, self.offset)
                        meta(conn, "last_write", time.time())
                        self.heartbeat(conn)
            except Exception:
                with self._counter_lock:
                    self._last_loss = time.time()
                    self._failed += 1
            finally:
                self._queue.task_done()
        self._queue.task_done()

    def flush(self, timeout: float = 5.0) -> bool:
        event = threading.Event()
        try:
            self._queue.put_nowait(("barrier", event))
        except queue.Full:
            return False
        return event.wait(timeout)

    def close(self) -> None:
        self.flush()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            return
        self._worker.join(timeout=1.0)
        if not self._worker.is_alive():
            try:
                with self._conn() as conn:
                    self.heartbeat(conn)
            except sqlite3.Error:
                pass

    def health(self) -> dict[str, Any]:
        with self._counter_lock:
            dropped, failed = self._dropped, self._failed
        return {
            "coverage_start": self._coverage_start,
            "population": "shared gateway requests only",
            "dropped_writes": dropped,
            "failed_writes": failed,
            "pending_writes": self._queue.qsize(),
            "queue_capacity": self._queue.maxsize,
            "retention_days": None,
        }

    def get(self, request_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM gateway_requests WHERE request_id=?", (request_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_requests(
        self,
        start: float,
        end: float,
        *,
        backend: str | None = None,
        outcome: str | None = None,
        request_id: str | None = None,
        limit: int = 50,
        before: int | None = None,
    ) -> dict[str, Any]:
        limit = max(1, min(limit, 200))
        clauses = ["started>=?", "started<?"]
        values: list[Any] = [start, end]
        for field, value in (
            ("backend", backend),
            ("outcome", outcome),
            ("request_id", request_id),
        ):
            if value is not None:
                clauses.append(f"{field}=?")
                values.append(value)
        if before is not None:
            clauses.append("id<?")
            values.append(before)
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM gateway_requests WHERE "
                + " AND ".join(clauses)
                + " ORDER BY id DESC LIMIT ?",
                (*values, limit + 1),
            ).fetchall()
        page = [dict(row) for row in rows[:limit]]
        return {"requests": page, "next": page[-1]["id"] if len(rows) > limit else None}

    def prune(self, *, now: float, retention_days: int, batch: int = 500) -> int:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id FROM gateway_requests WHERE started<? AND outcome!='running' "
                "ORDER BY id LIMIT ?",
                (now - retention_days * 86400, min(batch, 1000)),
            ).fetchall()
            if rows:
                conn.executemany(
                    "DELETE FROM gateway_requests WHERE id=?", [(row["id"],) for row in rows]
                )
        return len(rows)


class RequestTrace:
    """One request's small in-memory snapshot; no body or arbitrary upstream fields."""

    def __init__(self, timeline: GatewayTimeline | None, request_id: str, route: str) -> None:
        self.timeline = timeline
        self.row: dict[str, Any] = {
            "request_id": request_id,
            "started": time.time(),
            "route": route,
        }
        self._started_mono = time.monotonic()
        self._dispatched_mono: float | None = None
        self.outcome: Outcome | None = None
        self.status: int | None = None
        self.done = False
        self.stream_error = False
        if timeline is not None:
            timeline.begin(self.row)

    def mark(self, field: TimestampField) -> None:
        if field in self.row:
            return
        self.row[field] = time.time()
        now = time.monotonic()
        if field == "dispatched_at":
            self._dispatched_mono = now
            if self.timeline is not None:
                self.timeline.local(self.row)
        elif self._dispatched_mono is not None:
            duration_field = {
                "headers_at": "time_to_headers_s",
                "first_event_at": "time_to_first_event_s",
                "first_content_at": "time_to_first_content_s",
            }.get(field)
            if duration_field is not None:
                self.row[duration_field] = max(0.0, now - self._dispatched_mono)

    def identity(self, descriptor: Any, requested_model: str | None) -> None:
        identity = descriptor.identity
        backend = identity.get("engine")
        self.row["backend"] = backend if backend in BACKENDS else None
        resolved = identity.get("model") or descriptor.target.model.rsplit("/", 1)[-1]
        if isinstance(resolved, str) and resolved.startswith("/"):
            resolved = resolved.rsplit("/", 1)[-1]
        self.row["resolved_model"] = resolved[:200] if isinstance(resolved, str) else None
        if requested_model is not None:
            requested = (
                requested_model.rsplit("/", 1)[-1]
                if requested_model.startswith("/")
                else requested_model
            )
            self.row["requested_model"] = requested[:200]
        for key in ("profile_fingerprint", "generation_fingerprint"):
            value = identity.get(key)
            lengths = (20, 64) if key == "profile_fingerprint" else (64,)
            self.row[key] = (
                value
                if isinstance(value, str)
                and len(value) in lengths
                and re.fullmatch(r"[a-f0-9]+", value)
                else None
            )

    def observe_document(self, document: dict[str, Any]) -> None:
        self.mark("first_event_at")
        if isinstance(document.get("error"), dict):
            self.stream_error = True
        choices = document.get("choices")
        if isinstance(choices, list):
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta")
                content = delta.get("content") if isinstance(delta, dict) else choice.get("text")
                if isinstance(content, str) and content:
                    self.mark("first_content_at")
                    break
        self.observe_usage(document)

    def observe_usage(self, document: dict[str, Any]) -> None:
        usage = document.get("usage")
        if usage is not None and (not isinstance(usage, dict) or not usage):
            self.row["usage_invalid"] = 1
        if isinstance(usage, dict):
            found = False
            for key in ("prompt_tokens", "completion_tokens"):
                value = usage.get(key)
                if token(value) is not None:
                    if key in self.row and self.row[key] != value:
                        self.row["usage_invalid"] = 1
                    self.row[key] = value
                    found = True
                elif value is not None:
                    self.row["usage_invalid"] = 1
            details = usage.get("prompt_tokens_details")
            if details is not None and not isinstance(details, dict):
                self.row["usage_invalid"] = 1
            if isinstance(details, dict) and details.get("cached_tokens") is not None:
                cached = token(details["cached_tokens"])
                if cached is None or cached > self.row.get("prompt_tokens", -1):
                    self.row["usage_invalid"] = 1
                    self.row.pop("cached_tokens", None)
                else:
                    if "cached_tokens" in self.row and self.row["cached_tokens"] != cached:
                        self.row["usage_invalid"] = 1
                    self.row["cached_tokens"] = cached
            if found:
                self.row["usage_source"] = "upstream_response"
                self.row["usage_completeness"] = (
                    "complete"
                    if all(
                        self.row.get(k) is not None for k in ("prompt_tokens", "completion_tokens")
                    )
                    else "partial"
                )

    def terminal(self, outcome: Outcome, status: int | None) -> None:
        if self.outcome is None:
            self.outcome, self.status = outcome, status

    def finalize(self) -> None:
        if self.done:
            return
        self.done = True
        self.row["ended_at"] = time.time()
        self.row["elapsed_s"] = max(0.0, time.monotonic() - self._started_mono)
        self.row["outcome"] = self.outcome or "interrupted"
        self.row["http_status"] = self.status
        if self.timeline is not None:
            self.timeline.finish(self.row)
