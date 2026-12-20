"""Re-score private trial data and emit aggregate values only."""

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any

from experiments.ocr.monitor import rollup
from experiments.ocr.trial import record
from local_llm_admin.ocr_qualification import compare_load, compare_memory, evaluate
from local_llm_admin.ocr_trial import NANO, PADDLE, summary

MODELS = (PADDLE, NANO)


def score(rows: list[dict[str, Any]], refs: dict[str, Any]) -> dict[str, Any]:
    index = {(r["model"], r["case"], r["label"]): r for r in rows}
    expected = {(m, c, f"pass{i:02}") for m in MODELS for c in refs for i in range(1, 11)}
    if set(index) != expected or len(rows) != len(expected):
        raise ValueError("Incomplete or duplicate paired evidence")
    if any(not math.isfinite(r["ms"]) or r["ms"] <= 0 for r in rows):
        raise ValueError("Invalid elapsed time")
    cases = {}
    ratios = []
    quality = True
    for name, ref in refs.items():
        case = {}
        for model in MODELS:
            group = [index[model, name, f"pass{i:02}"] for i in range(1, 11)]
            grades = [evaluate(ref, r["result"]) for r in group]
            case[model] = dict(
                **summary(group),
                passed=sum(g["passed"] for g in grades),
                worst_cer=max(g["cer"] for g in grades),
                numeric_exact=all(g["numeric_exact"] for g in grades),
                table_structure=all(g["table_structure"] for g in grades),
                complete=all(g["complete"] for g in grades),
                distinct_outputs=len({json.dumps(r["result"], sort_keys=True) for r in group}),
            )
        quality &= (
            case[NANO]["passed"] == 10 and case[NANO]["worst_cer"] <= case[PADDLE]["worst_cer"]
        )
        pair = []
        for i in range(1, 11):
            a, b = (index[m, name, f"pass{i:02}"] for m in MODELS)
            if not a["error"] and not b["error"]:
                pair.append(a["ms"] / b["ms"])
                quality &= evaluate(ref, b["result"])["cer"] <= evaluate(ref, a["result"])["cer"]
            else:
                quality = False
        ratios.extend(pair)
        cases[name] = {**case, "paired_speedup": statistics.median(pair) if pair else None}
    overall = {m: summary([r for r in rows if r["model"] == m]) for m in MODELS}
    a, b = overall[PADDLE], overall[NANO]
    return dict(
        cases=cases,
        overall=overall,
        paired_speedup=statistics.median(ratios) if ratios else None,
        quality_pass=quality,
        speed_pass=not (a["failures"] or b["failures"])
        and b["median_ms"] <= 0.8 * a["median_ms"]
        and b["p95_ms"] <= a["p95_ms"],
    )


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def report(paired: Path, load: Path, cold: Path, extra: Path) -> dict[str, Any]:
    refs = read(Path(__file__).with_name("references.json"))["cases"]
    more = read(extra / "references.json")["cases"]
    rows = [read(p) for p in paired.glob("pass*.json")]
    if any(r["case"] not in refs | more for r in rows):
        raise ValueError("Unknown case")
    data = {}
    for name, group in (("frozen", refs), ("supplement", more)):
        data[name] = score([r for r in rows if r["case"] in group], group)
    data["nano_cold"] = {
        "ready_ms": [read(cold / f"ready-{i}.json")["ms"] for i in range(3)],
        "first_ms": [read(cold / f"cold{i}-{NANO}-english.json")["ms"] for i in range(3)],
    }
    data["load"] = {}
    memory = [json.loads(line) for line in (load / "memory.jsonl").read_text().splitlines()]
    for model, group, reservation in ((PADDLE, "paddle", 12), (NANO, "nano", 3)):
        baseline = read(load / f"baseline-{model}.json")
        combined = read(load / f"combined-{model}.json")
        sample = [r for r in memory if r["phase"] in ("baseline-" + model, "combined-" + model)]
        mem = rollup(sample, group, reservation)
        active = [r["by_group"][group] for r in sample if r["phase"] == "combined-" + model]
        ratios = compare_load(baseline, combined)
        if not active or not combined.get("ocr_pages"):
            raise ValueError("Missing combined evidence")
        data["load"][model] = dict(
            baseline=baseline,
            combined=combined,
            load=ratios,
            memory=mem,
            memory_check=compare_memory(mem),
            ocr_mean_cpu=statistics.mean(active),
        )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("paired", "load", "cold", "extra", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    record(args.output, report(args.paired, args.load, args.cold, args.extra))
