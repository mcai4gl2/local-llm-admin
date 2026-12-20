"""Replay the Muse adapter without loading a model."""

import json
from pathlib import Path

import httpx
import pytest

from experiments.muse import trial


def test_frozen_order_and_settings() -> None:
    stock = trial.schedule("stock")
    muse = trial.schedule("muse")
    assert len(muse) == len(stock) == 39
    assert [c["id"] for c in stock] == [c["id"] for c in muse]
    assert len(set(c["id"] for c in muse[:24])) == 24
    assert [c["id"] for c in muse[24:]] == ["code-3", "code-4", "code-6", "tools-3", "chat-5"] * 3
    assert stock[:24] == json.loads(Path(trial.SUITE).read_bytes())
    for a, b in zip(stock, muse, strict=True):
        assert a["body"]["messages"] == b["body"]["messages"]
        assert b["body"]["max_tokens"] == 8192
        assert b["body"]["repeat_penalty"] == 1
        assert "thinking_token_budget" not in b["body"]


async def ready() -> dict:
    return {"state": "ready"}


@pytest.mark.parametrize("mode", ["completed", "protocol_error", "timeout", "truncated"])
async def test_calculator(mode: str) -> None:
    async def reply(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if mode == "timeout":
            raise TimeoutError
        message = {"role": "assistant", "content": "3973"}
        finish = "length" if mode == "truncated" else "stop"
        if body["messages"][-1]["role"] == "user":
            args = "invalid" if mode == "protocol_error" else '{"expression":"137 * 29"}'
            message = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "type": "function",
                        "id": "one",
                        "function": {"name": "calculator", "arguments": args},
                    }
                ],
            }
            finish = "tool_calls"
        else:
            assert json.loads(body["messages"][-1]["content"])["result"] == 3973
        return httpx.Response(
            200,
            json={
                "choices": [{"message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 55, "completion_tokens": 8},
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(reply), base_url="http://localhost"
    ) as client:
        row = await trial.run_case(client, trial.schedule("muse")[8], "muse", ready, 32768)
    assert row["outcome"] == mode
    if mode == "completed":
        assert row["tokens"] == 16
        assert row["inputs"] == [55, 55]


@pytest.mark.parametrize("done", [True, False])
async def test_stream_schema(done: bool) -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream"]
        events = [
            {"choices": [{"delta": {"reasoning_content": "thinking"}}]},
            {"choices": [{"delta": {"content": '{"value":7}'}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 51, "completion_tokens": 6}},
        ]
        stream = "".join("data: " + json.dumps(x) + "\n\n" for x in events)
        return httpx.Response(200, text=stream + ("data: [DONE]\n\n" if done else ""))

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(reply), base_url="http://localhost"
    ) as client:
        row = await trial.smoke(client, "muse")
    assert row["ttft_s"] >= 0
    assert row["prompt_tokens"] == 51
    assert row["passed"] is done


def test_pressure_limit() -> None:
    assert not trial.unsafe([1, 2], 0)
    assert trial.unsafe([2, 2, 2], 0)
    assert trial.unsafe([4], 0)
    assert trial.unsafe([1], 2048)


def test_command_and_manifest(tmp_path: Path) -> None:
    lock = json.loads((Path(trial.__file__).parent / "lock.json").read_text())
    argv = trial.command(tmp_path, 32768)
    assert argv[argv.index("--host") + 1] == "127.0.0.1"
    assert argv[argv.index("--parallel") + 1] == "1"
    assert argv[argv.index("--ctx-size") + 1] == "32768"
    for name in lock["files"]:
        assert str(tmp_path / name) in argv
    with pytest.raises(ValueError):
        trial.command(tmp_path, 262144)
    with pytest.raises(FileNotFoundError):
        trial.verify(tmp_path)


def test_swap_units() -> None:
    assert trial.swap_mib("total = 2.00G used = 1.50G free = 0.50G") == 1536
    assert trial.swap_mib("used = 17.00M") == 17
    with pytest.raises(ValueError):
        trial.swap_mib("missing")


async def test_batch_stops_on_identity_error(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_smoke(*args: object) -> dict:
        return {"passed": True}

    async def fake_case(*args: object) -> dict:
        return {"outcome": "identity_error", "id": "tools-3"}

    monkeypatch.setattr(trial, "smoke", fake_smoke)
    monkeypatch.setattr(trial, "run_case", fake_case)
    rows: list[dict] = []
    async with httpx.AsyncClient() as client:
        with pytest.raises(RuntimeError, match="tool"):
            await trial.batch(client, "muse", "muse", ready, rows.append)
    assert rows[-1]["outcome"] == "identity_error"
    assert len(rows) == 2


async def test_resource_guard_cancels_work() -> None:
    import asyncio

    async def never() -> None:
        await asyncio.sleep(60)

    with pytest.raises(RuntimeError, match="resource"):
        await asyncio.wait_for(trial.guarded(never(), lambda: (4, 0, 100), lambda row: None), 2)


def test_stock_identity_bound_to_profile() -> None:
    from experiments.muse.window import stock_pid

    row = {
        "profile": "qwen4-stock-4bit-256k-bf16",
        "max_context": 262144,
        "state": "ready",
        "processes": [{"role": "native", "pid": 22}],
    }
    assert stock_pid(row) == 22
    with pytest.raises(ValueError):
        stock_pid({**row, "profile": "different"})


def test_paired_review_excludes_failed_transports_and_repeats() -> None:
    from experiments.muse import review

    def result(engine: str, elapsed: float) -> list[dict]:
        return [
            {
                "stage": "suite" if i < 24 else "repeat",
                "index": i,
                "id": c["id"],
                "outcome": "completed",
                "elapsed_s": elapsed,
                "tokens": 10,
                "inputs": [120],
                "rounds": [{"response": {"private": "sensitive"}}],
            }
            for i, c in enumerate(trial.schedule(engine))
        ]

    a, b = result("stock", 10), result("muse", 14)
    a[2]["outcome"] = "protocol_error"
    b[2]["elapsed_s"] = 200
    with pytest.raises(ValueError):
        review.summarize(a, set())
    with pytest.raises(ValueError):
        review.summarize(a[:-1], {2})
    left = review.summarize(a, {2, 24, 29, 34})
    right = review.summarize(b, set())
    assert left["passed"] == 23
    assert left["repeats_passed"] == 12
    assert "sensitive" not in json.dumps(left)
    paired = review.compare(left, right)
    assert paired["mutually_correct"] == 23
    assert paired["median_ratio"] == 1.4
    assert paired["repeat_gain"] == ["code-3"]
    assert paired["regressions"] == []
    assert review.compare(right, left)["regressions"] == ["code-3"]


async def test_recheck_only_same_owner() -> None:
    from experiments.muse import window

    owner = {"state": "ready", "processes": [{"pid": 2, "started": 4}], "profile": "stock"}
    transient = {**owner, "state": "starting"}
    reads = iter([transient, owner])
    assert await window.recheck(owner, reads.__next__) == owner
    for changed in ({"processes": []}, {**owner, "profile": "new"}, {**owner, "state": "unknown"}):
        reads = iter([changed, owner])
        with pytest.raises(window.IdentityError):
            await window.recheck(owner, reads.__next__)


@pytest.mark.parametrize("busy", [False, True])
async def test_resume_after_timeout(busy: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_smoke(*args: object) -> dict:
        return {"passed": True}

    async def fake_case(client: httpx.AsyncClient, case: dict, *args: object) -> dict:
        if case["id"] == "tools-3":
            message = {"message": {"content": "3973"}}
            return {"outcome": "completed", "rounds": [{"response": {"choices": [message]}}]}
        return {"outcome": "timeout" if case["id"] == "code-6" else "completed"}

    def slots(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/slots"
        return httpx.Response(200, json=[{"is_processing": busy}])

    monkeypatch.setattr(trial, "smoke", fake_smoke)
    monkeypatch.setattr(trial, "run_case", fake_case)
    rows: list[dict] = []
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(slots), base_url="http://localhost"
    ) as client:
        if busy:
            with pytest.raises(RuntimeError, match="idle"):
                await trial.batch(client, "muse", "muse", ready, rows.append, start=36)
        else:
            await trial.batch(client, "muse", "muse", ready, rows.append, start=36)
        assert [r["index"] for r in rows[2:]] == ([36] if busy else [36, 37, 38])
        assert rows[2]["outcome"] == "timeout"
