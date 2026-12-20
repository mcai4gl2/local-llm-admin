"""Private, paired OCR measurements. No production model registrations."""

import hashlib
import json
import math
import statistics
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import httpx

from .config import Settings
from .ocr import DEFAULT_LIMITS, DocumentResult, OcrError, validate_result
from .ocr_qualification import evaluate

NANO = "ocria-nano-trial"
PADDLE = "local-ocr"
REVISION = "a73024e37505ca1eefdd8ea46e33f297b3dece75"
Input = tuple[bytes, str]


class NanoResult(DocumentResult):
    precision: Literal["mixed"]


def validated(body: Any, model: str) -> dict[str, Any]:
    if model == PADDLE:
        return validate_result(body, Settings()).model_dump()
    if model != NANO or len(json.dumps(body).encode()) > DEFAULT_LIMITS.max_output_bytes:
        raise ValueError("Invalid trial response")
    result = NanoResult.model_validate(body)
    if (
        result.model != NANO
        or result.revision != REVISION
        or len(result.pages) > DEFAULT_LIMITS.max_pages
        or any(p.width_px * p.height_px > DEFAULT_LIMITS.max_pixels for p in result.pages)
    ):
        raise ValueError("Unexpected trial identity or dimensions")
    return result.model_dump()


def mapped(doc: Any, sizes: list[tuple[int, int]]) -> dict[str, Any]:
    if (
        doc.page_errors
        or doc.image_error_count
        or doc.total_pages != len(sizes)
        or len(doc.pages) != len(sizes)
    ):
        raise ValueError("Incomplete parse")
    pages = []
    for p, (width, height) in zip(doc.pages, sizes, strict=True):
        if p.width <= 0 or p.height <= 0:
            raise ValueError("Missing page geometry")
        sx, sy = width / p.width, height / p.height
        blocks = [
            {
                "kind": "text",
                "text": t.text,
                "bbox": [t.x * sx, t.y * sy, (t.x + t.width) * sx, (t.y + t.height) * sy],
            }
            for t in p.text_items
            if t.text.strip()
        ]
        pages.append(
            dict(
                number=p.page_num,
                width_px=width,
                height_px=height,
                text=p.text,
                markdown=p.markdown,
                blocks=blocks,
                complete=True,
                empty=not (p.text.strip() or p.markdown.strip() or blocks),
            )
        )
    return validated(
        dict(
            schema_version=1,
            model=NANO,
            revision=REVISION,
            precision="mixed",
            coordinate_units="pixels",
            pages=pages,
            complete=True,
            truncated=False,
            text="\n\n".join(p.text for p in doc.pages),
            markdown="\n\n".join(p.markdown for p in doc.pages),
        ),
        NANO,
    )


def checked_inputs(root: Path, refs: dict[str, Any]) -> dict[str, Input]:
    files = json.loads((root / "manifest.json").read_text())["files"]
    result = {}
    for name, ref in refs.items():
        ext = ref.get("extension", "pdf" if len(ref["pages"]) > 1 else "png")
        filename = f"{name}.{ext}"
        data = (root / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != files[filename]:
            raise ValueError("Frozen corpus changed")
        result[name] = (
            data,
            {"png": "image/png", "jpg": "image/jpeg", "pdf": "application/pdf"}[ext],
        )
    return result


def paired(count: int) -> Iterator[tuple[int, str]]:
    for i in range(1, count + 1):
        for model in (PADDLE, NANO) if i % 2 else (NANO, PADDLE):
            yield i, model


async def sample(
    client: httpx.AsyncClient, model: str, document: Input, ref: dict[str, Any]
) -> dict[str, Any]:
    from .ocr_benchmark import envelope

    request = envelope(*document, model=model)
    started = time.perf_counter()
    result: dict[str, Any] = {}
    error = None
    try:
        response = await client.post("chat/completions", json=request)
        response.raise_for_status()
        result = validated(json.loads(response.json()["choices"][0]["message"]["content"]), model)
    except httpx.TimeoutException:
        error = "timeout"
    except httpx.HTTPStatusError as exc:
        error = f"http-{exc.response.status_code}"
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, OcrError):
        error = "invalid"
    elapsed = (time.perf_counter() - started) * 1000
    return {
        "ms": elapsed,
        "error": error,
        "pages": len(result.get("pages", [])),
        "score": evaluate(ref, result),
        "result": result,
    }


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    times = sorted(r["ms"] for r in rows)
    return dict(
        count=len(rows),
        median_ms=statistics.median(times),
        p95_ms=times[math.ceil(0.95 * len(times)) - 1],
        min_ms=times[0],
        max_ms=times[-1],
        pages_s=1000 * sum(r["pages"] for r in rows) / sum(times),
        failures=sum(r["error"] is not None for r in rows),
        timeouts=sum(r["error"] == "timeout" for r in rows),
    )
