import math

import pytest

from experiments.decision.d1 import compare


def test_suite_and_development_separation() -> None:
    cases = compare.cases()
    assert len(cases) == len({c["id"] for c in cases}) == 60
    assert len({c["state"] for c in cases}) == 60
    for kind in ("noul", "choice", "score"):
        group = [c for c in cases if c["question"]["type"] == kind]
        assert len(group) == 20
        assert any(len(c["state"]) > 10000 for c in group)
    assert not {x["state"] for x in cases} & {x[0] for x in compare.workloads().values()}


def test_choice_uses_names() -> None:
    q = {"type": "choice", "criteria": {"a": "first", "b": "second"}}
    a = {"type": "choice", "choice": "b", "probabilities": {"b": 0.8, "a": 0.2}}
    assert compare.decode(q, {"q": a}) == [0.2, 0.8]
    for bad in ({"b": 1.0}, {"a": 0.2, "b": 0.9}, {"a": -0.2, "b": 1.2}):
        with pytest.raises(ValueError):
            compare.decode(q, {"q": {**a, "probabilities": bad}})
    with pytest.raises(ValueError):
        compare.decode(q, {})


@pytest.mark.parametrize("bad", [None, -1, 1.1, math.nan, math.inf, True])
def test_invalid_noul(bad: object) -> None:
    with pytest.raises(ValueError):
        compare.decode({"type": "noul"}, {"q": {"type": "noul", "noul": bad}})


def test_score_requires_mean_and_order() -> None:
    q = {"type": "score", "criteria": ["low", "high"]}
    a = {
        "type": "score",
        "legend": {"0": "low", "1": "high"},
        "score": 0.7,
        "probabilities": {"0": 0.3, "1": 0.7},
    }
    assert compare.decode(q, {"q": a}) == [0.3, 0.7]
    for bad in ({"score": 1}, {"score": -1}, {"legend": {"1": "low", "0": "high"}}):
        with pytest.raises(ValueError):
            compare.decode(q, {"q": {**a, **bad}})


def test_error_cost_and_metrics() -> None:
    assert compare.metrics("noul", [(1, [0.95, 0.05])])["cost"] == 5
    assert compare.metrics("noul", [(0, [0.2, 0.8])])["brier"] == pytest.approx(0.64)
    assert compare.metrics("choice", [(1, [0.1, 0.8, 0.1])])["brier"] == pytest.approx(0.06)
    assert compare.metrics("score", [(2, [0.25, 0.25, 0.5, 0])])["mae"] == 0.75


def test_summary_and_gate() -> None:
    rows = []
    for case in compare.cases():
        n = len(case["question"].get("criteria", [0, 1]))
        rows.append({"id": case["id"], "p": [float(i == case["label"]) for i in range(n)]})
    perfect = compare.summary(rows)
    assert perfect["noul"]["correct"] == 20
    rows[0]["p"] = [0.95, 0.05]
    worse = compare.summary(rows)
    assert worse["noul"]["confident_errors"] == 1
    data = {
        "quality": perfect,
        "rss_peak_mib": 16000,
        "warm": {k: {"p95_ms": 100} for k in compare.workloads()},
    }
    candidate = {**data, "rss_peak_mib": 5000}
    assert compare.blockers(data, candidate) == []
    assert "critical routing" in compare.blockers(data, {**candidate, "quality": worse})
    assert "memory" in compare.blockers(data, data)
    with pytest.raises(ValueError):
        compare.summary(rows[:-1])
    with pytest.raises(ValueError):
        compare.summary(rows[::-1])


def test_warm_nearest_rank() -> None:
    assert compare.timing(list(range(1, 21))) == {"median_ms": 10.5, "p95_ms": 19}
    with pytest.raises(ValueError):
        compare.timing([1, 2])


async def test_identical_request_sequence_and_measurements() -> None:
    from experiments.decision.d1 import run

    states: list[str] = []
    events: list[dict] = []

    async def infer(state: str, questions: dict) -> dict:
        states.append(state)
        answers = {}
        for key, q in questions.items():
            if q["type"] == "noul":
                answers[key] = {"type": "noul", "noul": 0.5}
            else:
                score = q["type"] == "score"
                keys = list(map(str, range(4))) if score else list(q["criteria"])
                answers[key] = {"type": q["type"], "probabilities": dict.fromkeys(keys, 0.25)}
                if score:
                    answers[key].update(
                        score=1.5, legend=dict(zip(keys, q["criteria"], strict=True))
                    )
                else:
                    answers[key]["choice"] = keys[0]
        return {"answers": answers, "usage": {"input_tokens": 42, "output_tokens": 0}}

    await run.evaluate(infer, events.append)
    assert len(states) == len(set(states)) == 123
    assert [e["id"] for e in events if e["stage"] == "case"] == [c["id"] for c in compare.cases()]
    assert len([e for e in events if e["stage"] == "warm"]) == 60
    assert all("state" not in e for e in events)
