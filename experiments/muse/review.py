"""Compute paired evidence from complete ordered records and explicit human judgments."""

from __future__ import annotations

from statistics import median

from experiments.muse.trial import REPEAT, Row, schedule


def summarize(rows: list[Row], failures: set[int]) -> Row:
    cases = schedule("stock")
    if len(rows) != len(cases) or not failures <= set(range(len(rows))):
        raise ValueError("incomplete or invalid review")
    scores = []
    for i, (row, case) in enumerate(zip(rows, cases, strict=True)):
        stage = "suite" if i < 24 else "repeat"
        if (row["index"], row["stage"], row["id"]) != (i, stage, case["id"]):
            raise ValueError("unexpected case order")
        if i not in failures and row["outcome"] != "completed":
            raise ValueError("failed transport requires an explicit failure")
        scores.append(
            {
                "case": case["id"],
                "passed": i not in failures,
                "transport": row["outcome"],
                "seconds": round(row["elapsed_s"], 3),
                "output_tokens": row["tokens"],
                "prompt_tokens": row["inputs"],
            }
        )
    return {
        "passed": sum(r["passed"] for r in scores[:24]),
        "repeats_passed": sum(r["passed"] for r in scores[24:]),
        "cases": scores,
    }


def compare(stock: Row, muse: Row) -> Row:
    pairs = list(zip(stock["cases"], muse["cases"], strict=True))
    correct = [(a, b) for a, b in pairs[:24] if a["passed"] and b["passed"]]
    ratio = None
    if correct:
        ratio = median(b["seconds"] for a, b in correct) / median(a["seconds"] for a, b in correct)
    gains = []
    regressions = [a["case"] for a, b in pairs[:24] if a["passed"] and not b["passed"]]
    for key in REPEAT:
        repeats = [(a, b) for a, b in pairs[24:] if a["case"] == key]
        before = sum(a["passed"] for a, b in repeats)
        after = sum(b["passed"] for a, b in repeats)
        if before <= 1 and after == 3:
            gains.append(key)
        if after < before and key not in regressions:
            regressions.append(key)
    return {
        "mutually_correct": len(correct),
        "median_ratio": ratio,
        "repeat_gain": gains,
        "regressions": regressions,
    }
