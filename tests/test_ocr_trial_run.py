import json
from pathlib import Path

import pytest

from experiments.ocr.trial import check_frozen, dimensions, preflight, record
from local_llm_admin.ocr import OcrError
from tests.ocr_fixtures import png


def test_guard() -> None:
    preflight(1, True, False)
    for args in ((2, True, False), (1, False, False), (1, True, True)):
        with pytest.raises(RuntimeError):
            preflight(*args)


def test_dimensions() -> None:
    assert dimensions(png(10, 5), "image/png") == [(10, 5)]
    with pytest.raises(OcrError):
        dimensions(b"bad", "image/png")


def test_immutable(tmp_path: Path) -> None:
    out = tmp_path / "sample.json"
    record(out, {"value": 123})
    with pytest.raises(FileExistsError):
        record(out, {})
    assert json.loads(out.read_text())["value"] == 123
    with pytest.raises(ValueError):
        check_frozen(out, "a" * 64)


def test_measurement_rollup() -> None:
    from experiments.ocr.monitor import rollup

    rows = [
        dict(
            pressure=1,
            ram=64,
            wired_limit=52,
            wired=22,
            swap=1,
            cpu=70,
            processes={"1": ["paddle", 3, 4], "2": ["nano", 1, 2], "3": ["other", 30, 31]},
        ),
        dict(
            pressure=1,
            ram=64,
            wired_limit=52,
            wired=24,
            swap=1.5,
            cpu=90,
            processes={"1": ["paddle", 4, 5], "2": ["nano", 2, 3], "3": ["other", 29, 31]},
        ),
    ]
    result = rollup(rows, "nano", 3)
    assert result["ocr_peak_gb"] == 3
    assert result["aggregate_peak_gb"] == 39
    assert result["swap_growth_gb"] == 0.5
    assert result["pressure_normal"]
    rows[0]["pressure"] = 2
    assert not rollup(rows, "nano", 3)["pressure_normal"]
    with pytest.raises(ValueError):
        rollup([], "paddle", 12)


def test_paired_score_requires_all_passes() -> None:
    from experiments.ocr.score import score
    from local_llm_admin.ocr_trial import NANO, PADDLE

    refs = {"english": {"pages": ["sample"]}}
    rows = [
        dict(
            model=m,
            case="english",
            label=f"pass{i:02}",
            ms=t,
            error=None,
            pages=1,
            result={
                "complete": True,
                "truncated": False,
                "pages": [{"number": 1, "text": "sample", "markdown": "sample"}],
            },
        )
        for i in range(1, 11)
        for m, t in ((PADDLE, 2), (NANO, 1))
    ]
    result = score(rows, refs)
    assert result["paired_speedup"] == 2
    assert result["speed_pass"] and result["quality_pass"]
    rows[1]["result"]["pages"][0]["text"] = "samplex"
    result = score(rows, refs)
    assert not result["quality_pass"]
    assert result["cases"]["english"][NANO]["distinct_outputs"] == 2
    with pytest.raises(ValueError):
        score(rows[:-1], refs)
    with pytest.raises(ValueError):
        score(rows + [rows[0]], refs)


def test_parser_subprocess_belongs_to_worker_even_with_absolute_path() -> None:
    from experiments.ocr.monitor import classify

    rows = {"10": ("1", 0.0), "11": ("10", 0.0), "12": ("11", 140.0), "13": ("12", 1.0)}
    names = {"10": "other", "11": "nano", "12": "other"}
    classify(rows, names)
    assert names == {"10": "other", "11": "nano", "12": "nano", "13": "nano"}
