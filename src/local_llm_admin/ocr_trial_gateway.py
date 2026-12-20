"""Temporary authenticated gateway for a private, serial OCR trial."""

import asyncio
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import Settings
from .ocr import DEFAULT_LIMITS, OcrError, parse_chat, read_limited_body
from .ocr_trial import NANO, PADDLE, validated

Handler = Callable[[str, bytes, str], Awaitable[dict[str, Any]]]


def gateway(key: str, recognize: Handler) -> FastAPI:
    if not key:
        raise ValueError("Trial requires a private key")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    slot = asyncio.Lock()

    @app.post("/v1/chat/completions")
    async def complete(request: Request) -> JSONResponse:
        if not secrets.compare_digest(
            request.headers.get("authorization", "").encode(), f"Bearer {key}".encode()
        ):
            return JSONResponse({}, status_code=401)
        if slot.locked():
            return JSONResponse({}, status_code=429)
        async with slot:
            try:
                async with asyncio.timeout(DEFAULT_LIMITS.document_timeout_s):
                    body = json.loads(
                        await read_limited_body(request, DEFAULT_LIMITS.max_body_bytes)
                    )
                    model = body.get("model") if isinstance(body, dict) else None
                    if model not in (NANO, PADDLE):
                        raise OcrError(400, "Unsupported model")
                    doc, mode = parse_chat(body, Settings(ocr_model_id=model))
                    result = validated(await recognize(model, doc.data, doc.media_type), model)
                    content = (
                        json.dumps(result, ensure_ascii=False)
                        if mode == "json"
                        else result["markdown"]
                    )
                    return JSONResponse(
                        {
                            "id": "chatcmpl-" + secrets.token_hex(12),
                            "object": "chat.completion",
                            "created": int(time.time()),
                            "model": model,
                            "choices": [
                                {
                                    "index": 0,
                                    "finish_reason": "stop",
                                    "message": {"role": "assistant", "content": content},
                                }
                            ],
                        },
                        headers={"Cache-Control": "no-store"},
                    )
            except OcrError as exc:
                return JSONResponse({}, status_code=exc.code)
            except TimeoutError:
                return JSONResponse({}, status_code=504)
            except (ValueError, TypeError):
                return JSONResponse({}, status_code=422)

    return app
