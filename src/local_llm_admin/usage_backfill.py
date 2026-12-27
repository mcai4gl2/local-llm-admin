"""Read-only import preview, or one explicit bounded v19 accounting import batch."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .usage_store import UsageStore


def preview(database: Path) -> dict[str, int]:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        version = int(db.execute("PRAGMA user_version").fetchone()[0])
        if version < 18:
            raise ValueError("Gateway timeline unavailable")
        state = dict(db.execute("SELECT key,value FROM usage_meta")) if version >= 19 else {}
        high = (
            int(state["cutover"])
            if "cutover" in state
            else int(db.execute("SELECT coalesce(max(id),0) FROM gateway_requests").fetchone()[0])
        )
        cursor = int(state.get("cursor", 0))
        pending = int(
            db.execute(
                "SELECT count(*) FROM gateway_requests WHERE id>? AND id<=?", (cursor, high)
            ).fetchone()[0]
        )
        return {"schema": version, "pending": pending, "cursor": cursor, "cutover": high}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--offset", type=int, help="Operations offset in minutes west of UTC")
    parser.add_argument("--batch", type=int, default=500)
    args = parser.parse_args()
    state = preview(args.database)
    if args.apply:
        if (
            state["schema"] != 19
            or args.offset is None
            or not -840 <= args.offset <= 840
            or not 1 <= args.batch <= 1000
        ):
            parser.error("Apply requires schema 19, an explicit offset and a batch of 1–1000")
        state = UsageStore(args.database).backfill(offset=args.offset, limit=args.batch)
    print(json.dumps(state))


if __name__ == "__main__":
    main()
