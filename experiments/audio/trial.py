"""Offline transcription controls. Keep all inputs and receipts private."""

import argparse
import hashlib
import json
import math
import os
import statistics
import tempfile
import time
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import regex
import soundfile as sf
from opencc import OpenCC
from scipy.signal import resample_poly

CONVERT = OpenCC("t2s")
LIMITS = {"en": (0.15,), "zh": (0.20,), "yue": (0.20,), "mixed": (0.25, 0.30)}


@contextmanager
def normalized(path: Path) -> Iterator[tuple[Path, float]]:
    try:
        data, rate = sf.read(path, dtype="float32", always_2d=True)
    except sf.LibsndfileError as exc:
        raise ValueError("Invalid audio") from exc
    if not 0 < len(data) <= 30 * rate or not np.isfinite(data).all():
        raise ValueError("Expected a finite clip up to 30 seconds")
    divisor = math.gcd(rate, 16000)
    mono = resample_poly(data.mean(axis=1), 16000 // divisor, rate // divisor)
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "clip.wav"
        sf.write(out, mono, 16000, subtype="PCM_16")
        yield out, len(mono) / 16000


def tokens(group: str, text: str) -> list[list[str]]:
    clean = CONVERT.convert(unicodedata.normalize("NFKC", text).casefold())
    units = regex.findall(r"\p{Latin}+|[\p{L}\p{N}]", clean.replace("’", "").replace("'", ""))
    if group == "mixed":
        english = [bool(regex.fullmatch(r"\p{Latin}+", u)) for u in units]
        return [
            [u for u, flag in zip(units, english, strict=True) if flag == match]
            for match in (False, True)
        ]
    if group == "en":
        return [regex.findall(r"\p{Latin}+|\p{N}+|\p{L}", clean.replace("’", "").replace("'", ""))]
    return [list("".join(units))]


def score(group: str, ref: str, hyp: str) -> list[tuple[int, int]]:
    counts = []
    for target, actual in zip(tokens(group, ref), tokens(group, hyp), strict=True):
        if not target:
            raise ValueError("Missing reference units")
        row = list(range(len(actual) + 1))
        for i, a in enumerate(target, 1):
            new = [i]
            for j, b in enumerate(actual, 1):
                new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (a != b)))
            row = new
        counts.append((row[-1], len(target)))
    return counts


def evaluate(
    cases: list[dict[str, str]], decode: Callable[[Path], str], receipts: Path
) -> dict[str, Any]:
    if not cases or cases[0]["group"] != "smoke":
        raise ValueError("Separate smoke sample required")
    seen = set()
    for i, case in enumerate(cases):
        with normalized(Path(case["path"])) as (wav, _):
            digest = hashlib.sha256(wav.read_bytes()).digest()
            if digest in seen:
                raise ValueError("Repeated audio")
            seen.add(digest)
            if i and case["group"] == "silence":
                if np.any(sf.read(wav)[0]):
                    raise ValueError("Expected silence")
                continue
        if i:
            if case["group"] not in LIMITS:
                raise ValueError("Unknown group")
            score(case["group"], case["ref"], "")
    summary: dict[str, Any] = {}
    with receipts.open("x") as log:
        receipts.chmod(0o600)
        for i, case in enumerate(cases):
            group = case["group"]
            with normalized(Path(case["path"])) as (wav, duration):
                start = time.perf_counter()
                try:
                    text = decode(wav).strip()
                    failure = None if text else "empty"
                except (ValueError, RuntimeError) as exc:
                    if isinstance(exc, RuntimeError) and "memory" in str(exc).lower():
                        raise
                    text, failure = "", type(exc).__name__
                seconds = time.perf_counter() - start
            log.write(
                json.dumps(
                    dict(index=i, seconds=seconds, duration=duration, text=text, failure=failure)
                )
                + "\n"
            )
            log.flush()
            if not i:
                if failure:
                    raise ValueError("Smoke decode failed")
                summary["first_decode_s"] = seconds
                continue
            if group == "silence":
                if failure and failure != "empty":
                    raise ValueError("Silence decode failed")
                summary["silence_nonempty"] = int(bool(text))
                continue
            limits = LIMITS[group]
            row = summary.setdefault(
                group,
                dict(
                    n=0,
                    failed=0,
                    errors=[0] * len(limits),
                    units=[0] * len(limits),
                    times=[],
                    duration_bins={},
                ),
            )
            row["n"] += 1
            row["failed"] += int(bool(failure))
            row["times"].append(seconds / duration)
            bucket = "0-5" if duration <= 5 else "5-15" if duration <= 15 else "15-30"
            counts = row["duration_bins"].setdefault(bucket, {"n": 0, "failed": 0})
            counts["n"] += 1
            counts["failed"] += int(bool(failure))
            for j, (errors, units) in enumerate(score(group, case["ref"], text)):
                row["errors"][j] += errors
                row["units"][j] += units
    for group in LIMITS.keys() & summary.keys():
        row = summary[group]
        row["median_rtf"] = statistics.median(row.pop("times"))
        row["rates"] = [e / n for e, n in zip(row["errors"], row["units"], strict=True)]
        row["screen"] = (
            row["n"] >= 10
            and not row["failed"]
            and row["median_rtf"] < 1
            and all(r <= limit for r, limit in zip(row["rates"], LIMITS[group], strict=True))
        )
    return summary


def decoder(name: str, checkpoint: Path) -> Callable[[Path], str]:
    if not checkpoint.is_dir():
        raise ValueError("Local checkpoint required")
    local = str(checkpoint.resolve())
    if name == "lfm":
        from mlx_vlm import generate, load
        from mlx_vlm.prompt_utils import apply_chat_template

        model, processor = load(local)
        prompt = apply_chat_template(
            processor,
            model.config,
            [{"role": "system", "content": "Perform ASR."}, ""],
            num_images=0,
            num_audios=1,
        )
        return lambda wav: (
            generate(
                model,
                processor,
                prompt,
                audio=[str(wav)],
                temperature=0.0,
                max_tokens=512,
                verbose=False,
            ).text
        )
    if name == "qwen":
        from mlx_audio.stt import load_model

        asr = load_model(local)
        return lambda wav: (
            asr.generate(sf.read(wav, dtype="float32")[0], temperature=0.0, max_tokens=512).text
        )
    import mlx.core as mx
    from mlx_whisper.transcribe import ModelHolder, transcribe

    ModelHolder.get_model(local, mx.float16)
    return lambda wav: transcribe(
        sf.read(wav, dtype="float32")[0], path_or_hf_repo=local, temperature=0.0, verbose=None
    )["text"]


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=["lfm", "whisper", "qwen"])
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir()
    cases = json.loads(args.manifest.read_text())
    start = time.perf_counter()
    decode = decoder(args.model, args.checkpoint)
    load_seconds = time.perf_counter() - start
    result = evaluate(cases, decode, args.out / "private.jsonl")
    import mlx.core as mx

    result.update(model=args.model, load_s=load_seconds, mlx_peak_bytes=mx.get_peak_memory())
    (args.out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
