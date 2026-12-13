"""Frozen Qwen4 gates reject incomplete, mismatched and selectively omitted evidence."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("qwen4_qualification", Path(__file__).parents[1] / "experiments/qwen4/qualification.py")
assert SPEC and SPEC.loader
q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(q)


def test_design_covers_all_bands_repeats_cache_conditions_and_overhead() -> None:
    cells = q.speed_schedule()
    assert len(cells) == 60
    assert len({c["id"] for c in cells}) == 60
    for band in (1, 8, 24, 120, 248):
        for cache in ("cold", "warm"):
            assert len([c for c in cells if c["band_k"] == band and c["cache"] == cache]) == 6
    assert len(q.overhead_schedule()) == 12
    assert len(q.task_suite()) == 24
    assert all(sum(c["category"] == cat for c in q.task_suite()) == 6
               for cat in ("code", "tools", "extraction", "chat"))


def test_no_evidence_is_unqualified_and_lists_every_gate() -> None:
    result = q.assess({})
    assert result["eligible"] is False
    assert set(q.REQUIRED_GATES) <= set(result["missing"])
    assert result["speed"] == []
    assert result["missing_speed_runs"] == 60


def speed_run(cell: dict, scale: float = 1.0) -> dict:
    return {**cell, "elapsed_s": scale * (cell["band_k"] + 1),
            "first_answer_s": scale, "prompt_tokens": cell["band_k"] * 1024,
            "completion_tokens": 512, "finish_reason": "length", "outcome": "completed",
            "cache_verified": True, "input_verified": True,
            "profile_fingerprint": "a" * 20, "settings_sha256": "b" * 64,
            "loaded_context": 262144, "request_id": cell["id"]}


def complete() -> dict:
    return {"candidate": "splash", "profile_fingerprint": "a" * 20,
            "settings_sha256": "b" * 64, "loaded_context": 262144,
            "gates": {name: {"status": "pass", "evidence": ["capture.json"]}
                      for name in q.REQUIRED_GATES},
            "speed_runs": [speed_run(c) for c in q.speed_schedule()],
            "observability": {name: {"status": "verified_gateway_host", "source": "capture.json",
                "units": "documented", "population": "shared_gateway",
                "sampling_s": 15, "reset": "new generation"}
                for name in q.OBSERVABILITY},
            "overhead_runs": [{**cell, "elapsed_s": 10.0, "dropped_records": 0,
                "profile_fingerprint": "a" * 20, "settings_sha256": "b" * 64,
                "cache_verified": True, "resource_evidence": "resources.json"}
                for cell in q.overhead_schedule()]}


def test_synthetic_complete_record_has_ten_speed_cells_and_no_statistical_claim() -> None:
    result = q.assess(complete())
    assert result["eligible"] is True
    assert len(result["speed"]) == 10
    assert all(c["samples"] == 6 and c["length_finishes"] == 6 for c in result["speed"])
    assert all(c["median_overhead"] == 0 for c in result["overhead"])


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "context", "fingerprint", "cache",
    "tokens", "settings", "nan", "unknown-telemetry", "missing-overhead", "overhead", "drops", "gate"])
def test_incomplete_or_confounded_evidence_cannot_qualify(mutation: str) -> None:
    doc = complete()
    if mutation == "missing":
        doc["speed_runs"].pop()
    elif mutation == "duplicate":
        doc["speed_runs"].append(copy.deepcopy(doc["speed_runs"][0]))
    elif mutation == "context":
        doc["speed_runs"][0]["loaded_context"] = 131072
    elif mutation == "fingerprint":
        doc["speed_runs"][0]["profile_fingerprint"] = "c" * 20
    elif mutation == "cache":
        doc["speed_runs"][0]["cache_verified"] = False
    elif mutation == "tokens":
        doc["speed_runs"][0]["input_verified"] = False
    elif mutation == "settings":
        doc["speed_runs"][0]["settings_sha256"] = "c" * 64
    elif mutation == "nan":
        doc["speed_runs"][0]["elapsed_s"] = float("nan")
    elif mutation == "unknown-telemetry":
        doc["observability"]["token_accounting"]["status"] = "unverified"
    elif mutation == "missing-overhead":
        doc["overhead_runs"].pop()
    elif mutation == "overhead":
        for row in doc["overhead_runs"]:
            if row["collection"] == "production":
                row["elapsed_s"] = 12
    elif mutation == "drops":
        doc["overhead_runs"][0]["dropped_records"] = 1
    else:
        doc["gates"]["near_limit_three_documents"]["status"] = "untested"
    assert q.assess(doc)["eligible"] is False


def test_comparison_requires_every_primary_cell_and_discloses_confounds() -> None:
    a, b = complete(), complete()
    b["candidate"] = "ollama"
    b["speed_runs"] = [speed_run(c, .8) for c in q.speed_schedule()]
    result = q.compare(a, b)
    assert result["speed_winner"] == "ollama"
    assert result["comparison"] == "deployment_comparison"
    b["gates"]["overflow_refusal"]["status"] = "fail"
    assert q.compare(a, b)["speed_winner"] is None


@pytest.mark.parametrize("field,value", [
    ("band_k", "248"), ("band_k", True), ("repeat", True),
    ("loaded_context", 262144.0), ("elapsed_s", 10**1000),
])
def test_malformed_run_fields_are_unqualified_without_crashing(field: str, value: object) -> None:
    doc = complete()
    doc["speed_runs"][0][field] = value
    assert q.assess(doc)["eligible"] is False
