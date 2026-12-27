"""Local dispatch accounting. One transaction per state transition, no payloads."""

from __future__ import annotations

import re
import sqlite3
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from .storage import Database

DAY = 86400
ORIGINS = ("gateway", "chat", "benchmark", "compatibility", "eval", "judge")
BACKENDS = ("mlx", "strata", "splash", "glimmer")
OUTCOMES = (
    "running",
    "completed",
    "upstream_error",
    "timeout",
    "disconnected",
    "cancelled",
    "interrupted",
    "rejected",
    "unknown_dispatch",
    "pending",
)
METRICS = (
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "cache_input",
    "cache_measured",
    "measured",
    "partial",
    "invalid",
    "input_measured",
    "output_measured",
)
DIMENSIONS = ("backend", "origin", "model", "client")
COUNTERS = ("attempts", *METRICS)
ADD = ",".join(f"{key}={key}+excluded.{key}" for key in COUNTERS)
TOTALS = ("requests", "missing", *OUTCOMES, *METRICS)
Row = dict[str, Any]


def model_label(value: object) -> str:
    """Keep repository namespaces while removing absolute filesystem paths."""
    if not isinstance(value, str) or not value:
        return "unknown"
    return (value.rsplit("/", 1)[-1] if value.startswith(("/", "~/")) else value)[:200] or "unknown"


def token(value: object) -> int | None:
    # Bound each field so a malformed upstream cannot overflow SQLite aggregates.
    return value if type(value) is int and 0 <= value <= 2**31 - 1 else None


def meta(db: sqlite3.Connection, key: str, value: float) -> None:
    db.execute("INSERT OR REPLACE INTO usage_meta VALUES (?,?)", (key, value))


def _settings(db: sqlite3.Connection) -> dict[str, float]:
    return dict(db.execute("SELECT key,value FROM usage_meta"))


def _bucket(db: sqlite3.Connection, row: Row, sign: int) -> None:
    outcome = row["outcome"]
    if row["dispatched_at"] is None:
        outcome = {"running": "pending", "interrupted": "unknown_dispatch"}.get(outcome, "rejected")
    hour = int((row["started"] - row["offset_min"] * 60) // 3600)
    key = (hour, row["offset_min"], row["origin"], row["backend"], row["model"], outcome)
    a, b, c = row["input_tokens"], row["output_tokens"], row["cached_tokens"]
    values = (
        1,
        a or 0,
        b or 0,
        c or 0,
        a if c is not None else 0,
        int(c is not None),
        int(a is not None and b is not None),
        int((a is None) != (b is None)),
        row["invalid"],
        int(a is not None),
        int(b is not None),
    )
    db.execute(
        f"INSERT INTO usage_hourly VALUES ({','.join('?' for _ in key + values)}) "
        f"ON CONFLICT(hour,offset_min,origin,backend,model,outcome) DO UPDATE SET {ADD}",
        (*key, *(sign * v for v in values)),
    )


def project(
    db: sqlite3.Connection, event: Mapping[str, Any], offset: int, *, correct: bool = False
) -> bool:
    """Caller holds a write transaction. Late starts and duplicate finishes are inert."""
    origin = event.get("origin", "gateway")
    if origin not in ORIGINS:
        raise ValueError("unknown usage origin")
    key = (origin, event["request_id"])
    old = db.execute("SELECT * FROM usage_attempts WHERE origin=? AND request_id=?", key).fetchone()
    outcome = event.get("outcome") or "running"
    if outcome not in OUTCOMES:
        raise ValueError("unknown outcome")
    started = event["started"]
    if old:
        if old["outcome"] != "running" and (not correct or outcome == "running"):
            return False
        if (
            old["dispatched_at"] is not None
            and not event.get("dispatched_at")
            and outcome == "running"
        ):
            return False
        started, offset = old["started"], old["offset_min"]
        _bucket(db, dict(old), -1)
    elif db.execute(
        "SELECT 1 FROM usage_meta WHERE key='closed_before' AND value>?", (started,)
    ).fetchone():
        return False
    dispatched = event.get("dispatched_at") or (old["dispatched_at"] if old else None)
    raw = [event.get(k) for k in ("prompt_tokens", "completion_tokens", "cached_tokens")]
    a, b, c = map(token, raw)
    invalid = bool(event.get("usage_invalid")) or any(
        v is not None and token(v) is None for v in raw
    )
    if c is not None and (a is None or c > a):
        c, invalid = None, True
    if dispatched is None:
        a = b = c = None
    backend = event.get("backend")
    model = model_label(event.get("resolved_model"))
    fingerprint = event.get("profile_fingerprint")
    if not isinstance(fingerprint, str) or not re.fullmatch(
        "[0-9a-f]{20}|[0-9a-f]{64}", fingerprint
    ):
        fingerprint = None
    row = dict(
        origin=origin,
        request_id=key[1],
        started=started,
        admitted_at=event.get("admitted_at"),
        dispatched_at=dispatched,
        ended_at=event.get("ended_at"),
        route=event.get("route"),
        backend=backend if backend in BACKENDS else "unknown",
        model=model or "unknown",
        profile=fingerprint,
        outcome=outcome,
        input_tokens=a,
        output_tokens=b,
        cached_tokens=c,
        invalid=int(invalid),
        provenance="response" if a is not None or b is not None else None,
        offset_min=offset,
    )
    db.execute(
        f"INSERT OR REPLACE INTO usage_attempts ({','.join(row)}) VALUES ({','.join(':' + k for k in row)})",
        row,
    )
    _bucket(db, row, 1)
    return True


def _add(target: dict[str, int], row: sqlite3.Row) -> None:
    n = row["attempts"]
    outcome = row["outcome"]
    target[outcome] += n
    if outcome in ("pending", "rejected", "unknown_dispatch"):
        return
    target["requests"] += n
    if outcome != "running":
        for name in METRICS:
            target[name] += row[name]
        target["missing"] += n - row["measured"] - row["partial"]


def _empty() -> dict[str, int]:
    return dict.fromkeys(TOTALS, 0)


class UsageStore(Database):
    def record(self, event: Row, *, offset: int = 0, correct: bool = False) -> None:
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            project(db, event, offset, correct=correct)

    def backfill(
        self, *, limit: int = 500, offset: int = 0, dry_run: bool = False
    ) -> dict[str, int]:
        """Freeze an import boundary, checkpoint each batch atomically with its projection."""
        with self._conn() as db:
            db.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
            state = _settings(db)
            high = (
                int(state["cutover"])
                if "cutover" in state
                else int(
                    db.execute("SELECT COALESCE(MAX(id),0) FROM gateway_requests").fetchone()[0]
                )
            )
            cursor = int(state.get("cursor", 0))
            rows = db.execute(
                "SELECT * FROM gateway_requests WHERE id>? AND id<=? ORDER BY id LIMIT ?",
                (cursor, high, max(1, min(limit, 1000))),
            ).fetchall()
            n = 0
            if not dry_run:
                for row in rows:
                    n += project(db, dict(row), offset)
                cursor = rows[-1]["id"] if rows else high
                meta(db, "cursor", cursor)
                meta(db, "cutover", high)
            return {"eligible": len(rows), "imported": n, "cursor": cursor, "cutover": high}

    def prune(self, now: float, detail_days: int, aggregate_days: int) -> None:
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            state = _settings(db)
            if state.get("cursor", 0) < state.get("cutover", 0):
                return
            floor = max(state.get("closed_before", 0), now - min(detail_days, aggregate_days) * DAY)
            meta(db, "closed_before", floor)
            db.execute(
                "DELETE FROM usage_attempts WHERE rowid IN (SELECT rowid FROM usage_attempts "
                "WHERE started<? AND outcome!='running' LIMIT 5000)",
                (floor,),
            )
            db.execute(
                "DELETE FROM usage_hourly WHERE attempts=0 OR (hour+1)*3600+offset_min*60<?",
                (now - aggregate_days * DAY,),
            )
            db.execute("DELETE FROM usage_gaps WHERE ended<?", (now - aggregate_days * DAY,))
            db.execute("DELETE FROM usage_images WHERE started<? AND state!='pending'", (floor,))

    def health(self) -> Row:
        with self._conn() as db:
            state: Row = _settings(db)
            state["gaps"] = [
                dict(row)
                for row in db.execute("SELECT * FROM usage_gaps ORDER BY started DESC LIMIT 32")
            ]
            state["unresolved"] = db.execute(
                "SELECT COUNT(*) FROM usage_attempts WHERE outcome='running'"
            ).fetchone()[0]
            state["first_event"] = db.execute(
                "SELECT MIN(hour*3600+offset_min*60) FROM usage_hourly WHERE attempts>0"
            ).fetchone()[0]
            return state

    def report(
        self,
        lo: float,
        hi: float,
        offset: int,
        *,
        include_quality: bool = True,
        backend: str | None = None,
        origin: str | None = None,
        model: str | None = None,
    ) -> Row:
        start, end = (int((ts - offset * 60) // 3600) for ts in (lo, hi))
        conditions = ["hour>=?", "hour<?", "attempts>0"]
        params: list[Any] = [start, end]
        for name, value in (("origin", origin), ("backend", backend), ("model", model)):
            if value:
                conditions.append(f"{name}=?")
                params.append(value)
        if not include_quality:
            conditions.append("origin IN ('gateway','chat')")
        step = 1 if end - start == 24 else 24
        series = {h: _empty() for h in range(start, end, step)}
        totals = _empty()
        groups: dict[str, dict[str, dict[str, int]]] = {d: {} for d in DIMENSIONS}
        heat = [[0] * 24 for _ in range(7)]
        offsets = set()
        with self._conn() as db:
            db.execute("BEGIN")
            state = _settings(db)
            gaps = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM usage_gaps WHERE started<? AND ended>=? ORDER BY started DESC LIMIT 100",
                    (hi, lo),
                )
            ]
            for r in db.execute(
                "SELECT * FROM usage_hourly WHERE " + " AND ".join(conditions), params
            ):
                hour = r["hour"]
                offsets.add(r["offset_min"])
                _add(totals, r)
                _add(series[start + ((hour - start) // step) * step], r)
                if r["outcome"] not in ("rejected", "pending", "unknown_dispatch"):
                    heat[(hour // 24 + 3) % 7][hour % 24] += r["attempts"]
                for dim, items in groups.items():
                    label = (
                        ("Shared client" if r["origin"] == "gateway" else "Admin")
                        if dim == "client"
                        else r[dim]
                    )
                    if label not in items:
                        items[label] = _empty()
                    _add(items[label], r)
        breakdown = {}
        for dim, items in groups.items():
            ranked = sorted(items.items(), key=lambda pair: (-pair[1]["requests"], pair[0]))
            output = [{"name": name, **counts} for name, counts in ranked[:20]]
            if len(ranked) > 20:
                output.append(
                    {
                        "name": "Other",
                        "other": True,
                        **{k: sum(c[k] for _, c in ranked[20:]) for k in TOTALS},
                    }
                )
            breakdown[dim] = output
        points = []
        for h, values in series.items():
            label = datetime.fromtimestamp(h * 3600, UTC).strftime(
                "%H:%M" if step == 1 else "%Y-%m-%d"
            )
            points.append({"label": label, "start": h * 3600 + offset * 60, **values})
        return {
            "gaps": gaps,
            "totals": totals,
            "groups": breakdown,
            "series": points,
            "heatmap": heat,
            "as_of": time.time(),
            "offset_min": offset,
            "calendar_changed": bool(offsets - {offset}),
            "coverage_start": state.get("coverage_start"),
            "hourly": step == 1,
        }

    def image_start(self, job: str, now: float) -> None:
        with self._conn() as db:
            db.execute(
                "INSERT OR IGNORE INTO usage_images(job,started,state,next_poll) VALUES(?,?,'pending',?)",
                (job, now, now),
            )

    def pending_images(self, now: float) -> list[str]:
        with self._conn() as db:
            db.execute(
                "UPDATE usage_images SET state='unknown' WHERE state='pending' AND (started<? OR polls>=120)",
                (now - DAY,),
            )
            rows = db.execute(
                "SELECT job FROM usage_images WHERE state='pending' AND next_poll<=? ORDER BY next_poll LIMIT 8",
                (now,),
            ).fetchall()
            db.executemany(
                "UPDATE usage_images SET polls=polls+1,next_poll=?+MIN(300,10*(polls+1)) WHERE job=?",
                [(now, r[0]) for r in rows],
            )
            return [r[0] for r in rows]

    def image_finish(
        self, job: str, state: str, now: float, start: float | None = None, end: float | None = None
    ) -> None:
        with self._conn() as db:
            db.execute(
                "UPDATE usage_images SET state=?,ended=?,execution_started=?,execution_ended=? WHERE job=? AND state IN ('pending','unknown')",
                (state, now, start, end, job),
            )

    def services(self, lo: float, hi: float) -> Row:
        queries = {
            "decision": (
                "decision_requests",
                "sum(CASE WHEN status='ok' THEN coalesce(samples,1) ELSE 0 END) reads,sum(n_questions) questions,sum(input_tokens) input_tokens",
            ),
            "tts": ("tts_requests", "sum(chars) characters,sum(audio_s) audio_seconds"),
            "embeddings": ("embed_requests", "sum(inputs) inputs,sum(tokens) tokens"),
            "ocr": ("service_requests", "sum(pages) pages,sum(input_bytes) input_bytes"),
        }
        data = {}
        with self._conn() as db:
            for key, (table, fields) in queries.items():
                extra = " AND service='paddleocr-vl'" if key == "ocr" else ""
                data[key] = dict(
                    db.execute(
                        f"SELECT count(*) requests, min(ts) first_event, sum(status!='ok') errors,{fields} "
                        f"FROM {table} WHERE ts>=? AND ts<?" + extra,
                        (lo, hi),
                    ).fetchone()
                )
            data["images"] = dict(
                db.execute(
                    "SELECT count(*) requests,min(started) first_event, sum(state='done') completed,"
                    "sum(state='pending') pending,sum(state='unknown') unknown,sum(state='error') errors,"
                    "sum(CASE WHEN execution_started BETWEEN started AND ended THEN execution_started-started END) queue_s,"
                    "sum(CASE WHEN execution_ended>=execution_started THEN execution_ended-execution_started END) execution_s,"
                    "sum(ended-started) elapsed_s FROM usage_images WHERE started>=? AND started<?",
                    (lo, hi),
                ).fetchone()
            )
        return data
