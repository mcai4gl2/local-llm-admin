"""Mac-only private collector. Requires an approved isolated window and loopback owner."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import httpx

from experiments.muse import trial
from experiments.qwen4.tasks import IdentityError

STOCK = "qwen4-stock-4bit-256k-bf16"


def read(*args: str) -> str:
    return subprocess.check_output(args, timeout=10, text=True).strip()


def stock_pid(row: trial.Row) -> int:
    if row["state"] != "ready" or row["profile"] != STOCK or row["max_context"] != 262144:
        raise ValueError("wrong stock profile")
    (pid,) = [p["pid"] for p in row["processes"] if p["role"] == "native"]
    return int(pid)


async def recheck(expected: trial.Row, identity: Callable[[], trial.Row]) -> trial.Row:
    """Tolerate a single loading observation only for the same known Splash generation."""
    current = await asyncio.to_thread(identity)
    if (
        expected.get("processes")
        and current.get("state") == "starting"
        and all(current.get(k) == expected.get(k) for k in ("processes", "profile", "fingerprint"))
    ):
        await asyncio.sleep(1)
        current = await asyncio.to_thread(identity)
    if current != expected:
        raise IdentityError("changed owner")
    return expected


async def run(engine: str, folder: Path, start: int = 0) -> None:
    os.umask(0o077)
    folder.mkdir(mode=0o700)
    stock = engine == "stock"
    port = 8085 if stock else 18091

    def identity() -> trial.Row:
        if stock:
            return json.loads(read("/Volumes/Models/splash/bin/splash", "status", "--json"))
        pid = int(read("lsof", "-nP", "-t", "-iTCP:18091", "-sTCP:LISTEN"))
        if pid != int(os.environ["TRIAL_PID"]):
            raise IdentityError("unexpected owner")
        return {"pid": pid, "started": read("ps", "-p", str(pid), "-o", "lstart=")}

    expected = identity()
    pid = stock_pid(expected) if stock else expected["pid"]
    key = os.environ["SPLASH_API_KEY"] if stock else Path("trial.key").read_text().strip()

    async def observe() -> trial.Row:
        return await recheck(expected, identity)

    def sample() -> tuple[int, float, int]:
        level = int(read("sysctl", "-n", "kern.memorystatus_vm_pressure_level"))
        swap = trial.swap_mib(read("sysctl", "-n", "vm.swapusage"))
        rss = int(read("ps", "-p", str(pid), "-o", "rss="))
        return level, swap, rss

    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}",
        trust_env=False,
        headers={"Authorization": "Bearer " + key},
        timeout=10,
    ) as client:
        models = (await client.get("/v1/models")).raise_for_status().json()["data"]
        model = expected["model"] if stock else "muse"
        if model not in {entry["id"] for entry in models}:
            raise IdentityError("model not advertised")
        with (
            (folder / "rows.jsonl").open("x") as rows,
            (folder / "memory.jsonl").open("x") as memory,
        ):

            def emit(row: trial.Row) -> None:
                print(json.dumps(row), file=rows, flush=True)
                os.fsync(rows.fileno())
                print(row.get("stage"), row.get("id"), row.get("outcome"), flush=True)

            emit(
                {
                    "stage": "start",
                    "engine": engine,
                    "identity": expected,
                    "suite": hashlib.sha256(trial.SUITE.read_bytes()).hexdigest(),
                }
            )
            async with asyncio.timeout(3600):
                await trial.guarded(
                    trial.batch(client, engine, model, observe, emit, start=start),
                    sample,
                    lambda row: print(json.dumps(row), file=memory, flush=True),
                )
            emit({"stage": "complete", "identity": await observe()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["stock", "muse"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--start", type=int, default=0)
    args = parser.parse_args()
    asyncio.run(run(args.engine, args.folder, args.start))
