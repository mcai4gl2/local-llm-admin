"""One offline macOS worker for the approved standalone d1 trial."""

from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from experiments.decision.d1 import compare

Infer = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]
Emit = Callable[[dict[str, Any]], None]


def rss() -> float:
    return (
        int(subprocess.check_output(["ps", "-p", str(os.getpid()), "-o", "rss="], text=True)) / 1024
    )


async def evaluate(infer: Infer, emit: Emit) -> None:
    async def measure(state: str, questions: compare.Row, stage: str, name: str) -> None:
        start = time.perf_counter()
        result = await infer(state, questions)
        ms = 1000 * (time.perf_counter() - start)
        if result["usage"]["output_tokens"] != 0 or set(result["answers"]) != set(questions):
            raise ValueError("unexpected API response")
        values = {k: compare.decode(q, {"q": result["answers"][k]}) for k, q in questions.items()}
        emit(
            {
                "stage": stage,
                "id": name,
                "ms": ms,
                "tokens": result["usage"]["input_tokens"],
                "p": values["q"],
            }
        )

    for name, (state, questions) in compare.workloads().items():
        for i in range(21):
            await measure(
                f"Example {name} {i + 10}. " + state, questions, "warm" if i else "first", name
            )
    for case in compare.cases():
        await measure(case["state"], {"q": case["question"]}, "case", case["id"])


async def openjev(emit: Emit) -> None:
    from openjev.api import SystemOneRequest
    from openjev.config import Settings
    from openjev.mlx_backend import MlxEngine
    from transformers import AutoTokenizer

    settings = Settings(backend="mlx", mlx_model=os.environ["OPENJEV_MLX_MODEL"])
    engine = MlxEngine(
        settings, AutoTokenizer.from_pretrained(settings.mlx_model, local_files_only=True)
    )
    emit({"stage": "loaded", "rss_mib": rss()})

    async def infer(state: str, questions: compare.Row) -> compare.Row:
        req = SystemOneRequest(state=state, questions=questions, model="openjev-latest")
        qs = {k: q.model_dump() for k, q in req.questions.items()}
        seed = int.from_bytes(
            hashlib.sha256(json.dumps([state, qs], sort_keys=True).encode()).digest()[:4], "big"
        )
        answers, inputs, outputs = await engine.decide(qs, state, seed)
        return {"answers": answers, "usage": {"input_tokens": inputs, "output_tokens": outputs}}

    try:
        await evaluate(infer, emit)
    finally:
        await engine.close()
    engine = None
    gc.collect()
    import mlx.core as mx

    mx.clear_cache()


async def liquid(emit: Emit, compiled: bool) -> None:
    import torch
    from transformers import AutoModel

    if not torch.backends.mps.is_available():
        raise RuntimeError("MPS required")
    model = (
        AutoModel.from_pretrained(
            str(Path("checkpoint").resolve()),
            local_files_only=True,
            trust_remote_code=True,
            dtype=torch.bfloat16,
        )
        .eval()
        .to("mps")
    )
    torch.mps.synchronize()
    emit({"stage": "loaded", "rss_mib": rss()})
    if compiled:
        model.compile()
    emit({"stage": "configured", "compiled": compiled})

    async def infer(state: str, questions: compare.Row) -> compare.Row:
        with torch.inference_mode():
            result = model.system_one(state, questions, score_readout="mean")
            torch.mps.synchronize()
        return result

    await evaluate(infer, emit)
    model = None
    if compiled:
        torch.compiler.reset()
    gc.collect()
    torch.mps.empty_cache()
    torch.mps.synchronize()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=["openjev", "compiled", "eager"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if sys.platform != "darwin" or os.getenv("HF_HUB_OFFLINE") != "1":
        parser.error("requires offline macOS environment")
    os.umask(0o077)
    start = time.perf_counter()
    with args.output.open("x") as stream:

        def emit(record: compare.Row) -> None:
            print(
                json.dumps(dict(record, elapsed=time.perf_counter() - start), allow_nan=False),
                file=stream,
                flush=True,
            )

        emit(
            {
                "stage": "begin",
                "backend": args.backend,
                "rss_mib": rss(),
                "suite": hashlib.sha256(json.dumps(compare.cases()).encode()).hexdigest(),
            }
        )
        if args.backend == "openjev":
            asyncio.run(openjev(emit))
        else:
            asyncio.run(liquid(emit, args.backend == "compiled"))
        gc.collect()
        emit(
            {
                "stage": "unloaded",
                "rss_mib": rss(),
                "rss_peak_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2,
            }
        )


if __name__ == "__main__":
    main()
