import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from local_llm_admin.ocr_benchmark import envelope, measure
from local_llm_admin.ocr_trial import NANO, checked_inputs, mapped, paired, sample, summary


def page() -> SimpleNamespace:
    item = SimpleNamespace(text="A", x=1, y=2, width=3, height=4)
    return SimpleNamespace(
        page_num=1, width=100, height=100, text="A", markdown="**A**", text_items=[item]
    )


def test_mapping() -> None:
    p = page()
    doc = SimpleNamespace(pages=[p], total_pages=1, page_errors=[], image_error_count=0)
    result = mapped(doc, [(200, 300)])
    assert result["pages"][0]["blocks"][0]["bbox"] == (2, 6, 8, 18)
    assert result["markdown"] == "**A**"
    assert result["model"] == NANO
    p.text = p.markdown = ""
    p.text_items = []
    assert mapped(doc, [(100, 100)])["pages"][0]["empty"]
    p.page_num = 2
    with pytest.raises(ValueError):
        mapped(doc, [(100, 100)])
    doc.page_errors = ["bad"]
    with pytest.raises(ValueError):
        mapped(doc, [(100, 100)])


def test_hash(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    path.write_bytes(b"test")
    (tmp_path / "manifest.json").write_text(
        json.dumps({"files": {"a.png": hashlib.sha256(b"test").hexdigest()}})
    )
    refs = {"a": {"pages": ["a"]}}
    assert checked_inputs(tmp_path, refs)["a"] == (b"test", "image/png")
    path.write_bytes(b"different")
    with pytest.raises(ValueError):
        checked_inputs(tmp_path, refs)


async def test_timeout_and_alias() -> None:
    assert envelope(b"image", "image/jpeg")["model"] == "local-ocr"
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content)["model"])
        raise httpx.ReadTimeout("private")

    async with httpx.AsyncClient(
        base_url="http://test/v1/", transport=httpx.MockTransport(handler)
    ) as client:
        row = await sample(client, NANO, (b"test", "image/jpeg"), {"pages": ["A"]})
    assert calls == [NANO]
    assert row["error"] == "timeout" and row["ms"] > 0 and row["pages"] == 0
    assert "private" not in str(row)


async def test_load_target() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.content)["model"]
        assert model in ("chat", "embed", NANO)
        return httpx.Response(502)

    async with httpx.AsyncClient(
        base_url="http://test/v1/", transport=httpx.MockTransport(handler)
    ) as client:
        result = await measure(
            client,
            {"chat_model": "chat", "embed_model": "embed", "ocr_model": NANO},
            ocr_document=b"test",
        )
        assert result["ocr_requests"] == 1 and result["ocr_pages"] == 0


def test_summary() -> None:
    rows = [{"ms": float(i), "pages": 1, "error": None} for i in range(1, 21)]
    rows[-1].update(error="timeout", pages=0)
    result = summary(rows)
    assert result["p95_ms"] == 19 and result["median_ms"] == 10.5
    assert result["pages_s"] == pytest.approx(19000 / 210)
    assert result["failures"] == result["timeouts"] == 1
    assert list(paired(2)) == [(1, "local-ocr"), (1, NANO), (2, NANO), (2, "local-ocr")]


async def test_trial_gateway() -> None:
    from local_llm_admin.ocr_trial_gateway import gateway
    from tests.ocr_fixtures import png

    async def recognize(model: str, data: bytes, media: str) -> dict:
        assert model == NANO and media in ("image/png", "application/pdf", "image/jpeg")
        doc = SimpleNamespace(pages=[page()], total_pages=1, page_errors=[], image_error_count=0)
        return mapped(doc, [(100, 100)])

    app = gateway("test-only", recognize)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        route = "/v1/chat/completions"
        assert (await client.post(route)).status_code == 401
        client.headers["authorization"] = "Bearer test-only"
        for data, media in [
            (png(), "image/png"),
            (b"%PDF-1.7", "application/pdf"),
            (bytes.fromhex("ffd8ffc00008080010001001"), "image/jpeg"),
        ]:
            response = await client.post(route, json=envelope(data, media, model=NANO))
            assert response.status_code == 200
            assert json.loads(response.json()["choices"][0]["message"]["content"])["text"] == "A"
        assert (
            await client.post(route, json=envelope(b"bad", "image/png", model=NANO))
        ).status_code == 400


async def test_preview_only_allows_trial_or_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from argparse import Namespace

    from local_llm_admin.ocr_benchmark import run

    config = tmp_path / "config.json"
    args = Namespace(config=config, phase="combined", run=False, requests=30)
    config.write_text(json.dumps({"base": "http://litellm.example.com:4000", "ocr_model": NANO}))
    await run(args)
    preview = json.loads(capsys.readouterr().out)
    assert preview["ocr_model"] == NANO and not preview["executes"]
    config.write_text(
        json.dumps({"base": "http://litellm.example.com:4000", "ocr_model": "unknown"})
    )
    with pytest.raises(ValueError):
        await run(args)


async def test_trial_busy_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from local_llm_admin.ocr import OcrLimits
    from local_llm_admin.ocr_trial_gateway import gateway
    from tests.ocr_fixtures import png

    entered = asyncio.Event()

    async def blocked(model: str, data: bytes, media: str) -> dict:
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError

    monkeypatch.setattr(
        "local_llm_admin.ocr_trial_gateway.DEFAULT_LIMITS", OcrLimits(document_timeout_s=0.1)
    )
    app = gateway("only-for-tests", blocked)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": "Bearer only-for-tests"},
    ) as client:
        body = envelope(png(), "image/png", model=NANO)
        route = "/v1/chat/completions"
        first = asyncio.create_task(client.post(route, json=body))
        await asyncio.wait_for(entered.wait(), 1)
        assert (await client.post(route, json=body)).status_code == 429
        assert (await first).status_code == 504


def test_distinct_trial_identity() -> None:
    from local_llm_admin.ocr import OcrError
    from local_llm_admin.ocr_trial import PADDLE, validated

    doc = SimpleNamespace(pages=[page()], total_pages=1, page_errors=[], image_error_count=0)
    result = mapped(doc, [(100, 100)])
    with pytest.raises(OcrError):
        validated(result, PADDLE)
    for field, bad in (("model", PADDLE), ("revision", "a" * 40), ("precision", "bf16")):
        with pytest.raises(ValueError):
            validated({**result, field: bad}, NANO)
    with pytest.raises(ValueError):
        mapped(doc, [(8000, 8000)])
    doc.pages[0].text_items[0].x = 150
    with pytest.raises(ValueError):
        mapped(doc, [(100, 100)])
