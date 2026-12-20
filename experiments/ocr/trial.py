"""Isolated Mac trial. Run from the staged bundle with a private cache and PYTHONPATH."""

import argparse
import asyncio
import base64
import hashlib
import json
import math
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from local_llm_admin.ocr import DEFAULT_LIMITS, OcrError, _image_dimensions, document_from_bytes
from local_llm_admin.ocr_benchmark import measure
from local_llm_admin.ocr_trial import NANO, PADDLE, REVISION, checked_inputs, mapped, paired, sample
from local_llm_admin.ocr_trial_gateway import gateway


def record(path: Path, data: Any) -> None:
    with path.open("x") as stream:
        json.dump(data, stream, ensure_ascii=False)


def check_frozen(path: Path, digest: str) -> None:
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Trial manifest mismatch")


def preflight(pressure: int, ready: bool, busy: bool) -> None:
    if pressure != 1 or ready is not True or busy is not False:
        raise RuntimeError("Defer trial until pressure and OCR health are normal")


def dimensions(data: bytes, media: str) -> list[tuple[int, int]]:
    document_from_bytes(data, media)
    if media != "application/pdf":
        return [_image_dimensions(data, media)]
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(data) as pdf:
        if not 1 <= len(pdf) <= DEFAULT_LIMITS.max_pages:
            raise OcrError(413, "Page limit")
        sizes = []
        for i in range(len(pdf)):
            w, h = pdf.get_page_size(i)
            scale = DEFAULT_LIMITS.render_dpi / 72
            width, height = math.ceil(w * scale), math.ceil(h * scale)
            if min(width, height) <= 0 or width * height > DEFAULT_LIMITS.max_pixels:
                raise OcrError(413, "Pixel limit")
            sizes.append((width, height))
        return sizes


def worker() -> None:
    from liteparse import LiteParse, models

    installed = models.list()
    if not any(m.complete and m.name == "ocria-nano" and m.version == "1.5.2" for m in installed):
        raise RuntimeError("Pinned Nano unavailable")
    parser = LiteParse(
        ocr_backend="ocria-nano",
        ocr_failure_fatal=True,
        ocr_enabled=True,
        output_format="markdown",
        num_workers=1,
        pool_size=1,
        continue_on_page_error=False,
        dpi=144,
        quiet=True,
        max_pages=16,
        parse_timeout=225,
    )
    print("ready", flush=True)
    for line in sys.stdin.buffer:
        try:
            body = json.loads(line)
            data = base64.b64decode(body["data"], validate=True)
            sizes = dimensions(data, body["media"])
            parsed = parser.parse(data)
            result = mapped(parsed, sizes)
        except Exception as exc:
            result = {"failure": type(exc).__name__}
        print(json.dumps(result, ensure_ascii=False), flush=True)


class Nano:
    def __init__(self) -> None:
        self.proc: asyncio.subprocess.Process | None = None

    async def start(self) -> float:
        start = time.perf_counter()
        self.proc = await asyncio.create_subprocess_exec(
            "/usr/bin/sandbox-exec",
            "-p",
            "(version 1)(allow default)(deny network*)",
            sys.executable,
            __file__,
            "worker",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            limit=16000000,
        )
        assert self.proc.stdout
        if await asyncio.wait_for(self.proc.stdout.readline(), 60) != b"ready\n":
            raise RuntimeError("Worker unavailable")
        return (time.perf_counter() - start) * 1000

    async def stop(self) -> None:
        if self.proc and self.proc.returncode is None:
            assert self.proc.stdin
            self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 5)
            except TimeoutError:
                self.proc.kill()
                await self.proc.wait()
        self.proc = None

    async def recognize(self, data: bytes, media: str) -> dict[str, Any]:
        assert self.proc and self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(
            json.dumps({"media": media, "data": base64.b64encode(data).decode()}).encode() + b"\n"
        )
        await self.proc.stdin.drain()
        try:
            response = json.loads(await asyncio.wait_for(self.proc.stdout.readline(), 235))
        except (TimeoutError, asyncio.CancelledError):
            await self.stop()
            raise
        if "failure" in response:
            print("worker failure", response["failure"], flush=True)
            raise OcrError(422, "Unusable parse")
        return response


def pressure() -> int:
    return int(subprocess.check_output(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]))


def inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    root = Path("corpus")
    extra = Path("extra")
    check_frozen(
        root / "manifest.json", "33b63df7b1308f527ef33afebe7003a9c6145bd0b9e8bbd077e206fd4d4fc1cc"
    )
    check_frozen(
        Path("references.json"), "d591362346d39a59bfff8c6e8044edce2c1d8cdb26c3362581fd7ab56bc05975"
    )
    check_frozen(
        extra / "manifest.json", "75a469a0086bc7028046988d10a1bcbd531ad2776e4abda7222a48f0817c71ec"
    )
    check_frozen(
        extra / "references.json",
        "85a91d6bfaac664518b7ee7f25d13f3f1ae147d2c2061f766611fed1228dffcd",
    )
    refs = json.loads(Path("references.json").read_text())["cases"]
    more = json.loads((extra / "references.json").read_text())["cases"]
    return refs | more, checked_inputs(root, refs) | checked_inputs(extra, more)


class TrialTransport(httpx.AsyncBaseTransport):
    """Dispatch actual requests to the SDK or the two live interactive gateways."""

    def __init__(self, route: Callable[[httpx.Request], Awaitable[httpx.Response]]) -> None:
        self.route = route

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await self.route(request)


async def run(mode: str, out: Path) -> None:
    from dotenv import dotenv_values
    from litellm import acompletion
    from monitor import Monitor

    settings = dotenv_values(Path(os.environ["TRIAL_ENV"]))
    check_frozen(Path("nano-macos.sha256"), REVISION + "001d3f20711023f32434e13a")
    subprocess.run(
        ["shasum", "-a", "256", "-c", "nano-macos.sha256"], check=True, stdout=subprocess.DEVNULL
    )
    refs, docs = inputs()
    out.mkdir(mode=0o700)
    secret = secrets.token_hex(32)
    sidecar_key = json.loads(sys.stdin.readline())["key"]
    sidecar = "http://127.0.0.1:" + settings.get("DECISION_GATEWAY_PORT", "8082") + "/v1/"
    inference = "http://127.0.0.1:" + settings["INFERENCE_PORT"] + "/v1/"
    native = "http://127.0.0.1:" + settings["OCR_PORT"] + "/health"
    nano = Nano()
    monitor = Monitor()
    phase_name = "preflight"
    stopped = asyncio.Event()

    async def observe() -> None:
        try:
            with (out / "memory.jsonl").open("x") as stream:
                while True:
                    info = await asyncio.to_thread(monitor.sample)
                    stream.write(json.dumps(dict(phase=phase_name, **info)) + "\n")
                    stream.flush()
                    if info["pressure"] != 1 or Path("STOP").exists():
                        return
                    await asyncio.sleep(1)
        finally:
            stopped.set()

    async with httpx.AsyncClient(timeout=250, trust_env=False) as upstream:

        async def guard() -> None:
            health = (await upstream.get(native, timeout=3)).raise_for_status().json()
            preflight(await asyncio.to_thread(pressure), health["ready"], health["busy"])
            if stopped.is_set() or Path("STOP").exists():
                raise RuntimeError("Trial stopped")

        async def post(base: str, endpoint: str, body: dict[str, Any], key: str) -> httpx.Response:
            return await upstream.post(
                base + endpoint, json=body, headers={"Authorization": "Bearer " + key}
            )

        async def recognize(model: str, data: bytes, media: str) -> dict[str, Any]:
            from local_llm_admin.ocr_benchmark import envelope

            if model == NANO:
                return await nano.recognize(data, media)
            response = await post(sidecar, "chat/completions", envelope(data, media), sidecar_key)
            if not response.is_success:
                raise OcrError(response.status_code, "Paddle unavailable")
            return json.loads(response.json()["choices"][0]["message"]["content"])

        await guard()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            base = f"http://127.0.0.1:{sock.getsockname()[1]}/v1"
            server = uvicorn.Server(
                uvicorn.Config(gateway(secret, recognize), log_level="error", access_log=False)
            )
            observer = asyncio.create_task(observe())
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    if task.done():
                        raise RuntimeError("Gateway startup failed")
                    await asyncio.sleep(0.01)

                async def route(request: httpx.Request) -> httpx.Response:
                    if stopped.is_set() or Path("STOP").exists():
                        raise RuntimeError("Trial interrupted")
                    body = json.loads(request.content)
                    model = body.pop("model")
                    if model not in (NANO, PADDLE):
                        if request.url.path.endswith("embeddings"):
                            return await post(
                                sidecar, "embeddings", {"model": model, **body}, sidecar_key
                            )
                        return await post(
                            inference,
                            "chat/completions",
                            {"model": model, **body},
                            settings["INFERENCE_API_KEY"],
                        )
                    try:
                        result = await acompletion(
                            model="openai/" + model,
                            api_base=base,
                            api_key=secret,
                            num_retries=0,
                            max_retries=0,
                            caching=False,
                            timeout=245,
                            **body,
                        )
                        return httpx.Response(200, json=result.model_dump())
                    except Exception as exc:
                        print("adapter", type(exc).__name__, flush=True)
                        return httpx.Response(getattr(exc, "status_code", 502) or 502)

                async with httpx.AsyncClient(
                    base_url=base + "/", transport=TrialTransport(route)
                ) as client:

                    async def one(model: str, name: str, label: str) -> None:
                        nonlocal phase_name
                        phase_name = f"{label}-{model}"
                        await guard()
                        row = await sample(client, model, docs[name], refs[name])
                        record(
                            out / f"{label}-{model}-{name}.json",
                            dict(model=model, case=name, label=label, **row),
                        )
                        print(
                            label,
                            model,
                            name,
                            round(row["ms"]),
                            row["error"],
                            row["score"]["passed"],
                            flush=True,
                        )
                        if row["error"] and (row["error"] != "http-422" or label == "warm"):
                            raise RuntimeError("Stop after failed transport")

                    if mode == "cold":
                        for i in range(3):
                            await guard()
                            record(out / f"ready-{i}.json", {"ms": await nano.start()})
                            await one(NANO, "english", f"cold{i}")
                            await nano.stop()
                        return
                    await nano.start()
                    for model in (PADDLE, NANO):
                        await one(model, "english", "warm")
                    if mode in ("smoke", "paired"):
                        for index, model in paired(10 if mode == "paired" else 1):
                            for name in docs:
                                if mode == "paired" or name in (
                                    "noisy",
                                    "scanned-pdf",
                                    "blank",
                                    "table",
                                    "searchable",
                                ):
                                    await one(model, name, f"pass{index:02}")
                    if mode == "load":
                        chat_models = (
                            (
                                await upstream.get(
                                    inference + "models",
                                    headers={
                                        "Authorization": "Bearer " + settings["INFERENCE_API_KEY"]
                                    },
                                )
                            )
                            .raise_for_status()
                            .json()
                        )
                        if chat_models["data"][0].get("max_model_len") != 262144:
                            raise RuntimeError("Profile changed")
                        chat = chat_models["data"][0]["id"]
                        sidecar_models = (
                            (
                                await upstream.get(
                                    sidecar + "models",
                                    headers={"Authorization": "Bearer " + sidecar_key},
                                )
                            )
                            .raise_for_status()
                            .json()
                        )
                        embed = next(m["id"] for m in sidecar_models["data"] if "embed" in m["id"])
                        for model in (PADDLE, NANO):
                            for phase in ("baseline", "combined"):
                                phase_name = phase + "-" + model
                                await guard()
                                data = docs["english"][0] if phase == "combined" else None
                                res = await measure(
                                    client,
                                    {"chat_model": chat, "embed_model": embed, "ocr_model": model},
                                    ocr_document=data,
                                )
                                record(out / f"{phase}-{model}.json", res)
                                print(phase, model, res, flush=True)
                                if res["errors"]:
                                    raise RuntimeError("Load failure")
            finally:
                server.should_exit = True
                try:
                    await task
                finally:
                    await nano.stop()
                    observer.cancel()
                    await asyncio.gather(observer, return_exceptions=True)
                if observer.done() and not observer.cancelled():
                    await observer
                    raise RuntimeError("Pressure or operator stop")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["worker", "smoke", "paired", "cold", "load"])
    parser.add_argument("output", nargs="?")
    args = parser.parse_args()
    if args.mode == "worker":
        worker()
    elif args.output:
        asyncio.run(run(args.mode, Path(args.output)))
