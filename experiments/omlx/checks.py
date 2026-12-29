"""Additional native probes. Private transcripts stay in the isolated directory."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from experiments.omlx.window import budgets, matches, prompt, refused
from experiments.qwen4.tasks import collect_task


async def checks(model: str, port: int, directory: Path, bundle: Path) -> None:
    cases = {c["id"]: c for c in json.loads(bundle.read_text())["cases"]}
    tasks = json.loads(Path("experiments/qwen4/task-suite-off.json").read_text())
    headers = {"Authorization": "Bearer " + os.environ["TRIAL_KEY"]}
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", headers=headers, trust_env=False, timeout=420
    ) as client:

        async def observe() -> dict[str, Any]:
            models = (await client.get("/v1/models", timeout=10)).raise_for_status().json()["data"]
            if model not in {m["id"] for m in models}:
                raise RuntimeError("identity")
            return {"model": model}

        async def send(
            name: str,
            body: dict[str, Any],
            expected: dict[str, str] | None = None,
            cache: bool = True,
        ) -> dict[str, Any]:
            start = time.monotonic()
            r = await client.post(
                "/v1/chat/completions",
                json=dict(body, model=model, stream=False),
                headers={} if cache else {"X-oMLX-Cache": "off"},
            )
            d = r.json()
            choice = (d.get("choices") or [{}])[0]
            answer = choice.get("message", {}).get("content") or ""
            row = {
                "id": name,
                "status": r.status_code,
                "elapsed": time.monotonic() - start,
                "usage": d.get("usage"),
                "finish": choice.get("finish_reason"),
                "error_code": (d.get("error") or {}).get("code") if r.is_error else None,
                "refused": refused(r.status_code, r.text),
                "match": matches(name, answer, expected),
            }
            print(json.dumps(row), flush=True)
            (directory / (name + ".json")).write_bytes(r.content)
            return row

        await observe()
        test = cases["total-context-overflow"]["body"]
        normal = await send("control", dict(test, max_tokens=64))
        if normal["status"] != 200:
            raise RuntimeError("basic generation failed")
        fit, over = budgets(normal["usage"]["prompt_tokens"])
        await send("overflow", dict(test, max_tokens=over))
        await send("exact", dict(test, max_tokens=fit))
        # Force an early disconnect and confirm the following request completes.
        async with client.stream(
            "POST",
            "/v1/chat/completions",
            json=dict(
                test,
                model=model,
                max_tokens=256,
                stream=True,
                messages=[
                    {"role": "user", "content": "Count from one to 200, one number per line."}
                ],
            ),
        ) as stream:
            stream.raise_for_status()
            async for line in stream.aiter_lines():
                if line.startswith("data:") and line[5:].strip() != "[DONE]":
                    event = json.loads(line[5:])
                    if any(c.get("delta", {}).get("content") for c in event.get("choices", [])):
                        print(json.dumps({"id": "disconnect", "visible": True}), flush=True)
                        break
        await send("after-disconnect", dict(test, max_tokens=64))
        for case in tasks:
            result = await collect_task(client, case, model=model, observe=observe, timeout_s=200)
            (directory / (case["id"] + ".json")).write_text(json.dumps(result))
            print(
                json.dumps({k: result.get(k) for k in ("id", "outcome", "elapsed_s")}), flush=True
            )
            if result["outcome"] in (
                "identity_error",
                "identity_changed",
                "timeout",
                "transport_error",
            ):
                raise RuntimeError("task aborted")
        sample = dict(test, max_tokens=128)
        if os.getenv("TRIAL_BACKEND") == "omlx":
            base = prompt(32768, 0, True)
            for label, text, use in (
                ("restart", base, True),
                ("uncached", base, False),
                ("changed", base.replace("digit is 3", "digit is 7"), True),
            ):
                await send(
                    label, dict(sample, messages=[{"role": "user", "content": text}]), cache=use
                )
        for size in (131072, 262016):
            sample["messages"] = [{"role": "user", "content": prompt(size, 0, False)}]
            r = await send(str(size), sample)
            if r["status"] != 200:
                return
        case = cases["tool-history"]
        await send("tool-history", case["body"], case["expected"])


if __name__ == "__main__":
    asyncio.run(checks(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
