"""Exclusive foreground Muse server. Run through the shared engine guard."""

from __future__ import annotations

import hashlib
import json
import os
import re
import runpy
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import FrameType

ROOT = Path(__file__).resolve().parent


def unsafe(levels: list[int], swap_growth_mib: float) -> bool:
    return (
        levels[-1] >= 4 or (len(levels) >= 3 and min(levels[-3:]) >= 2) or swap_growth_mib >= 2048
    )


LOCK = json.loads(Path(__file__).with_name("lock.json").read_bytes())


def command(root: Path, context: int) -> list[str]:
    if context not in (32768, 65536, 131072, 262144):
        raise ValueError("expected 32768, 65536, 131072 or 262144")
    target, draft = sorted(LOCK["files"])
    return [
        str(root / "llama-b13530/llama-server"),
        "-m",
        str(root / target),
        "--model-draft",
        str(root / draft),
        "--spec-type",
        "draft-dflash",
        "--spec-draft-n-max",
        "15",
        "-ngld",
        "999",
        "-ngl",
        "999",
        "-fa",
        "on",
        "--jinja",
        "--cache-type-k",
        "f16",
        "--cache-type-v",
        "f16",
        "--ctx-size",
        str(context),
        "--parallel",
        "1",
        "--no-context-shift",
        "--no-webui",
        "--host",
        "127.0.0.1",
        "--port",
        "18091",
        "--reasoning-budget",
        "4096",
        "--alias",
        "muse-glimmer-1.5-30b",
        "--api-key-file",
        str(root / "server.key"),
    ]


def swap_mib(text: str) -> float:
    match = re.search(r"\bused\s*=\s*([0-9.]+)([KMG])", text)
    if not match:
        raise ValueError("cannot determine swap usage")
    return float(match[1]) * {"K": 1 / 1024, "M": 1, "G": 1024}[match[2]]


def sample() -> tuple[int, float]:
    def read(key: str) -> str:
        return subprocess.check_output(["sysctl", "-n", key], text=True, timeout=5)

    return int(read("kern.memorystatus_vm_pressure_level")), swap_mib(read("vm.swapusage"))


def preflight(root: Path) -> None:
    owner = root.parent / "run/mlx.lock/owner"
    expected = {f"pid={os.getppid()}", "cmd=serve_glimmer"}
    if not owner.is_file() or not expected.issubset(owner.read_text().splitlines()):
        raise RuntimeError("Launch through the shared engine guard")
    splash = root.parent / "splash"
    control = runpy.run_path(str(splash / "lib/control.py"))
    if control["observe"](splash)["state"] != "absent":
        raise RuntimeError("Splash ownership remains or is unknown")
    control["_resident_guard"](splash)
    ports = control["native_ports"](splash)
    for port in (*ports.values(), 18091, 7860, 8188, 8081, 8083):
        if control["listeners"](port):
            raise RuntimeError("GPU service or listener remains")
    for pidfile in (
        "run/mlx-server.pid",
        "comfyui/run/comfyui.pid",
        "strata/run/strata.pid",
        "decision/run/openjev.pid",
        "tts/run/qwen-tts.pid",
    ):
        path = root.parent / pidfile
        if path.exists() and control["process"](int(path.read_text().strip())) is not None:
            raise RuntimeError("GPU owner remains")
    for name, (size, digest) in LOCK["files"].items():
        path = root / name
        with path.open("rb") as stream:
            if (
                path.stat().st_size != size
                or hashlib.file_digest(stream, "sha256").hexdigest() != digest
            ):
                raise ValueError("Glimmer weight verification failed")


def serve(root: Path, context: int) -> None:
    argv = command(root, context)
    preflight(root)
    level, initial = sample()
    if level != 1:
        raise RuntimeError("Memory pressure must be normal")
    key = root / "server.key"
    with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        stream.write(secrets.token_hex(32) + "\n")
    levels = [level]
    try:
        with subprocess.Popen(
            argv, env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(root)}
        ) as server:
            try:
                while server.poll() is None:
                    time.sleep(2)
                    level, swap = sample()
                    levels = [*levels[-2:], level]
                    if unsafe(levels, swap - initial):
                        raise RuntimeError("Glimmer memory limit reached")
                if server.returncode:
                    raise RuntimeError("Glimmer exited unexpectedly")
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=25)
                    except subprocess.TimeoutExpired:
                        server.kill()
    finally:
        key.unlink(missing_ok=True)


def interrupt(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    (size,) = sys.argv[1:]
    serve(ROOT, int(size))
