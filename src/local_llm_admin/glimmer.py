"""Exclusive, single-slot llama.cpp engine managed by the Mac foreground wrapper."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx
import psutil

from .backend_types import (
    EngineObservation,
    EngineSpec,
    EngineTarget,
    InferenceDescriptor,
    OwnedProcess,
)
from .chat import ChatTarget
from .jobs import Step

MODEL = "muse-glimmer-1.5-30b"
URL = "http://127.0.0.1:18091"
SIZE = "256k"
CONTEXT = 262144


class GlimmerBackend:
    restart_on_change = False
    spec = EngineSpec(
        "glimmer",
        "Muse Glimmer 1.5 30B",
        True,
        frozenset({"chat", "profiles"}),
        45,
        180,
        240,
        ports=(18091,),
    )

    def __init__(self, root: Path) -> None:
        self.root = root
        self.key = root / "server.key"
        self.owner = root.parent / "run/mlx.lock/owner"
        self.binary = root / "llama-b13530/llama-server"

    def targets(self) -> list[EngineTarget]:
        return [EngineTarget("glimmer", SIZE)]

    def validate(self, target: EngineTarget) -> None:
        if target not in self.targets():
            raise ValueError("Unknown Glimmer profile")

    def preflight(self, target: EngineTarget) -> None:
        self.validate(target)
        try:
            files = json.loads((self.root / "lock.json").read_bytes())["files"]
            if len(files) != 2 or not all(
                (self.root / f).stat().st_size == v[0] for f, v in files.items()
            ):
                raise ValueError("Invalid weights")
            if not all(os.access(path, os.X_OK) for path in (self.binary, self.root / "glimmer")):
                raise ValueError("Missing Glimmer executable")
        except (OSError, KeyError, TypeError) as exc:
            raise ValueError("Missing Glimmer files") from exc

    def intent(self, target: EngineTarget) -> str:
        self.validate(target)
        return target.serialize()

    def observe(self) -> EngineObservation:
        unknown = EngineObservation("glimmer")
        try:
            lines = self.owner.read_text().splitlines() if self.owner.exists() else []
            if "cmd=serve_glimmer" not in lines:
                if self.key.exists():
                    return unknown
                return EngineObservation("glimmer", state="absent")
            wrapper = psutil.Process(int(lines[0].removeprefix("pid=")))
            if wrapper.cmdline()[-2:] != [str(self.root / "glimmer"), str(CONTEXT)]:
                return unknown
            (controller,) = wrapper.children()
            if controller.cmdline()[-3:] != ["-I", str(self.root / "serve.py"), str(CONTEXT)]:
                return unknown
            (native,) = [p for p in controller.children() if p.exe() == str(self.binary)]
            args = native.cmdline()
            if any(
                args[args.index(k) + 1] != v
                for k, v in {
                    "--alias": MODEL,
                    "--ctx-size": str(CONTEXT),
                    "--port": "18091",
                    "--api-key-file": str(self.key),
                    "--host": "127.0.0.1",
                }.items()
            ):
                return unknown
            if not any(
                c.status == psutil.CONN_LISTEN
                and c.laddr.port == 18091
                and c.laddr.ip == "127.0.0.1"
                for c in native.net_connections(kind="tcp")
            ):
                return unknown
            members = (
                OwnedProcess(
                    controller.pid, controller.create_time(), controller.exe(), "controller"
                ),
                OwnedProcess(native.pid, native.create_time(), native.exe(), "native"),
            )
            return EngineObservation(
                "glimmer",
                SIZE,
                {
                    "pid": wrapper.pid,
                    "started": wrapper.create_time(),
                    "native": native.pid,
                    "native_started": native.create_time(),
                },
                "starting",
                ownership="verified",
                identity="verified",
                processes=members,
            )
        except (OSError, psutil.Error, ValueError, IndexError):
            return unknown

    def inference(self, model: str | None = None) -> InferenceDescriptor:
        from .backends import BackendUnavailable

        if self.observe().reference != SIZE:
            raise BackendUnavailable("Unverified Glimmer owner")
        try:
            if self.key.is_symlink() or self.key.stat().st_mode & 0o077:
                raise ValueError
            key = self.key.read_text().strip()
            if len(key) != 64:
                raise ValueError
        except (OSError, ValueError):
            raise BackendUnavailable("Missing private Glimmer credential") from None
        return InferenceDescriptor(
            ChatTarget(URL, MODEL, key),
            defaults={"max_tokens": 8192},
            current_only=True,
            estimate_usage=False,
            identity={"configured_context": CONTEXT, "target_label": "Muse Glimmer 1.5 30B · 256K"},
        )

    def ready(self) -> bool:
        try:
            target = self.inference().target
            with httpx.Client(timeout=3, trust_env=False) as client:
                doc = (
                    client.get(
                        URL + "/v1/models", headers={"Authorization": "Bearer " + target.api_key}
                    )
                    .raise_for_status()
                    .json()
                )
            return self.inference_ready(doc)
        except (ValueError, httpx.HTTPError):
            return False

    def inference_ready(self, health: Any) -> bool:
        return isinstance(health, dict) and any(
            isinstance(x, dict) and x.get("id") == MODEL for x in health.get("data", [])
        )

    async def serving_inference(self) -> InferenceDescriptor:
        from .backends import BackendUnavailable

        if not await asyncio.to_thread(self.ready):
            raise BackendUnavailable("Glimmer is loading")
        return await asyncio.to_thread(self.inference)

    def compatibility_info(self, health: Any, model_info: Mapping[str, Any]) -> dict[str, Any]:
        return {"model_id": MODEL, "loaded_context": CONTEXT}

    async def details(self, *, job_running: bool = False) -> Mapping[str, Any]:
        observed = await asyncio.to_thread(self.observe)
        return {
            "running": observed.running,
            "target_options": [
                {"value": "glimmer:256k", "label": self.spec.label, "max_context": CONTEXT}
            ],
            "reference": observed.reference,
            "ready": observed.running and await asyncio.to_thread(self.ready),
            "note": "Text only · 256K slot · one request at a time · near-limit retrieval unverified.",
        }

    def status_observation(self, details: Mapping[str, Any]) -> EngineObservation:
        return self.observe()

    def step(self, action: str, optional: bool = False) -> Step:
        return Step(
            "Glimmer " + action,
            argv=[sys.executable, "-m", "local_llm_admin.glimmer", str(self.root), action],
            optional=optional,
            timeout_s=240 if action == "start" else 50,
        )

    def start_steps(self, target: EngineTarget) -> list[Step]:
        self.validate(target)
        return [self.step("start")]

    def switch_steps(self, target: EngineTarget) -> list[Step]:
        raise ValueError("Only one Glimmer profile is available")

    def stop_steps(self, optional: bool = False) -> list[Step]:
        return [self.step("stop", optional)]

    async def queue_count(self) -> int | None:
        return None

    def stop_preparation(self, queue: int | None, force: bool) -> list[Step]:
        return []

    def stop(self) -> None:
        obs = self.observe()
        if not obs.running:
            return
        if not obs.processes:
            raise RuntimeError("Unverified Glimmer owner")
        member = obs.processes[0]
        controller = psutil.Process(member.pid)
        if controller.create_time() != member.started or self.observe() != obs:
            raise RuntimeError("Glimmer changed owners")
        controller.terminate()
        for _ in range(80):
            if not self.observe().running:
                return
            time.sleep(0.5)
        raise RuntimeError("Glimmer did not release ownership")

    def start(self) -> None:
        self.preflight(self.targets()[0])
        if self.observe().running:
            raise RuntimeError("Glimmer already active")
        with (self.root / "server.log").open("wb") as log:
            child = subprocess.Popen(
                [str(self.root / "glimmer"), str(CONTEXT)],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        deadline = time.monotonic() + 180
        try:
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError("Glimmer failed to start")
                if self.ready() and (self.observe().generation or {}).get("pid") == child.pid:
                    return
                time.sleep(1)
            raise RuntimeError("Glimmer startup timeout")
        except BaseException:
            if child.poll() is None:
                for proc in psutil.Process(child.pid).children():
                    if str(self.root / "serve.py") in proc.cmdline():
                        proc.terminate()
                child.wait(timeout=35)
            raise


if __name__ == "__main__":
    engine = GlimmerBackend(Path(sys.argv[1]))
    if sys.argv[2] == "start":
        engine.start()
    elif sys.argv[2] == "stop":
        engine.stop()
    else:
        raise SystemExit(2)
