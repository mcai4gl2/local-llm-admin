"""Check the exclusive Glimmer launcher without starting a GPU runtime."""

import runpy
from pathlib import Path

import pytest


def test_glimmer_windows(tmp_path: Path) -> None:
    launcher = runpy.run_path("host/glimmer/serve.py")
    for size in (32768, 65536, 131072, 262144):
        argv = launcher["command"](tmp_path, size)
        for flag, value in {
            "--ctx-size": str(size),
            "--parallel": "1",
            "--host": "127.0.0.1",
            "--api-key-file": str(tmp_path / "server.key"),
            "--alias": "muse-glimmer-1.5-30b",
        }.items():
            assert argv[argv.index(flag) + 1] == value
        assert "--no-context-shift" in argv
    with pytest.raises(ValueError):
        launcher["command"](tmp_path, 524288)


def test_glimmer_pressure() -> None:
    unsafe = runpy.run_path("host/glimmer/serve.py")["unsafe"]
    assert not unsafe([1, 2], 100)
    assert unsafe([2, 2, 2], 0)
    assert unsafe([4], 0)
    assert unsafe([1], 2048)


def test_pressure_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess
    import sys

    serve = runpy.run_path("host/glimmer/serve.py")["serve"]
    samples = iter([(1, 0), (4, 1)])
    key = tmp_path / "server.key"
    children: list[subprocess.Popen[bytes]] = []

    def start(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
        assert key.stat().st_mode & 0o777 == 0o600
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        children.append(child)
        return child

    from types import SimpleNamespace

    monkeypatch.setitem(serve.__globals__, "preflight", lambda root: None)
    monkeypatch.setitem(serve.__globals__, "sample", lambda: next(samples))
    monkeypatch.setitem(serve.__globals__, "subprocess", SimpleNamespace(Popen=start))
    monkeypatch.setitem(serve.__globals__, "time", SimpleNamespace(sleep=lambda _: None))
    with pytest.raises(RuntimeError, match="memory limit"):
        serve(tmp_path, 262144)
    assert children[0].poll() is not None
    assert not key.exists()


def test_glimmer_requires_wrapper(tmp_path: Path) -> None:
    launcher = runpy.run_path("host/glimmer/serve.py")
    with pytest.raises(RuntimeError, match="engine guard"):
        launcher["preflight"](tmp_path / "glimmer")


def test_glimmer_artifact_pins() -> None:
    import json

    launcher = runpy.run_path("host/glimmer/serve.py")
    assert launcher["LOCK"] == json.loads(Path("experiments/muse/lock.json").read_bytes())
    assert launcher["swap_mib"]("used = 1.50G") == 1536
    with pytest.raises(ValueError, match="swap"):
        launcher["swap_mib"]("unavailable")


def test_backend_registry(tmp_path: Path) -> None:
    from local_llm_admin.backends import build_registry
    from local_llm_admin.config import Settings
    from local_llm_admin.engines import ComfyClient, StrataClient
    from local_llm_admin.mlx import MlxClient

    settings = Settings(mlx_root=tmp_path)
    root = tmp_path / "glimmer"
    root.mkdir()
    (root / "glimmer").touch()
    registry = build_registry(
        settings, MlxClient(settings), ComfyClient(settings), StrataClient(settings)
    )
    backend = registry.get("glimmer")
    target = registry.parse("glimmer:256k")
    assert backend.intent(target) == "glimmer:256k"
    assert backend.observe().state == "absent"
    assert not registry.from_status({"glimmer": {"ready": False}})[0].running
    with pytest.raises(ValueError):
        backend.preflight(target)
    with pytest.raises(ValueError):
        registry.parse("glimmer:512k")
    (root / "server.key").touch()
    assert backend.observe().ownership == "unknown"
    with pytest.raises(ValueError):
        backend.inference()


async def test_glimmer_selector(tmp_path: Path) -> None:
    from local_llm_admin.glimmer import GlimmerBackend

    engine = GlimmerBackend(tmp_path)
    details = await engine.details()
    assert details["target_options"][0]["max_context"] == 262144
    assert not details["ready"]
    assert not engine.inference_ready({"data": [{"id": "foreign"}]})
    assert engine.inference_ready({"data": [{"id": "muse-glimmer-1.5-30b"}]})


async def test_verified_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import secrets
    from types import SimpleNamespace
    from unittest.mock import Mock

    import httpx
    import psutil

    from local_llm_admin.glimmer import MODEL, GlimmerBackend

    root = tmp_path / "glimmer"
    root.mkdir()
    backend = GlimmerBackend(root)
    backend.owner.parent.mkdir(parents=True)
    backend.owner.write_text("pid=11\ncmd=serve_glimmer\n")
    backend.key.write_text(secrets.token_hex(32))
    backend.key.chmod(0o600)
    wrapper, controller, native = [Mock(pid=i) for i in (11, 12, 13)]
    wrapper.cmdline.return_value = [str(root / "glimmer"), "262144"]
    wrapper.children.return_value = [controller]
    controller.cmdline.return_value = ["python", "-I", str(root / "serve.py"), "262144"]
    controller.exe.return_value = "/bin/python"
    controller.children.return_value = [native]
    native.exe.return_value = str(backend.binary)
    native.cmdline.return_value = runpy.run_path("host/glimmer/serve.py")["command"](root, 262144)
    listener = SimpleNamespace(
        status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip="127.0.0.1", port=18091)
    )
    native.net_connections.return_value = [listener]
    for process in (wrapper, controller, native):
        process.create_time.return_value = 1234.0
    monkeypatch.setattr(psutil, "Process", {11: wrapper, 12: controller}.__getitem__)
    client = Mock()
    client.get.return_value.raise_for_status.return_value.json.return_value = {
        "data": [{"id": MODEL}]
    }
    from contextlib import nullcontext

    monkeypatch.setattr(httpx, "Client", lambda **kw: nullcontext(client))
    assert (await backend.details())["ready"]
    assert (await backend.serving_inference()).target.model == MODEL
    assert backend.start_steps(backend.targets()[0])[0].argv
    assert backend.stop_steps()[0].argv
    backend.key.chmod(0o644)
    assert not backend.ready()
    listener.laddr.port = 18092
    with pytest.raises(RuntimeError):
        backend.stop()
    controller.terminate.assert_not_called()
    listener.laddr.port = 18091

    def release() -> None:
        backend.key.unlink()
        backend.owner.unlink()

    controller.terminate.side_effect = release
    backend.stop()
    controller.terminate.assert_called_once()
    assert not backend.observe().running
