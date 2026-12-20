from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from experiments.audio.trial import normalized, score


def test_audio_cleanup(tmp_path: Path) -> None:
    path = tmp_path / "input.wav"
    sf.write(path, np.zeros((8000, 2)), 8000)
    with pytest.raises(RuntimeError):
        with normalized(path) as (wav, duration):
            assert duration == 1
            assert sf.info(wav).channels == 1
            assert sf.info(wav).samplerate == 16000
            assert not sf.read(wav)[0].any()
            raise RuntimeError
    assert not wav.exists()
    path.write_bytes(b"broken")
    with pytest.raises(ValueError):
        with normalized(path):
            pytest.fail()


def test_mixed() -> None:
    assert score("mixed", "開個 API test ３", "开个 api 3") == [(0, 3), (1, 2)]
    assert score("mixed", "開 api", "") == [(1, 1), (1, 1)]
    with pytest.raises(ValueError):
        score("mixed", "開", "開")


def test_monolingual() -> None:
    assert score("en", "It's OK!", "its ok 啊") == [(1, 2)]
    assert score("yue", "唔係", "不是") == [(2, 2)]
    assert score("zh", "說話", "说话") == [(0, 2)]


def test_run(tmp_path: Path) -> None:
    from experiments.audio.trial import evaluate

    cases = []
    for i in range(11):
        path = tmp_path / f"{i}.wav"
        sf.write(path, np.full(16000, i / 12), 16000)
        cases.append({"path": str(path), "group": "en", "ref": "secret test"})
    cases[0]["group"] = "smoke"
    with pytest.raises(ValueError):
        evaluate(cases + cases[:1], lambda _: "test", tmp_path / "bad")
    predictions = iter(["smoke", ""] + ["secret test"] * 9)
    result = evaluate(cases, lambda _: next(predictions), tmp_path / "receipts")
    assert result["en"]["errors"] == [2]
    assert result["en"]["units"] == [20]
    assert result["en"]["failed"] == 1
    assert not result["en"]["screen"]
    assert "secret" not in str(result)
    assert "mixed" not in result
    with pytest.raises(FileExistsError):
        evaluate(cases, lambda _: "test", tmp_path / "receipts")


def test_controls(tmp_path: Path) -> None:
    from experiments.audio.trial import evaluate

    smoke = tmp_path / "smoke.wav"
    silent = tmp_path / "silent.wav"
    sf.write(smoke, np.ones(16000), 16000)
    sf.write(silent, np.zeros(16000), 16000)
    controls = [{"group": "smoke", "path": str(smoke)}, {"group": "silence", "path": str(silent)}]
    result = evaluate(controls, lambda _: "hallucination", tmp_path / "log")
    assert result["silence_nonempty"] == 1
    with pytest.raises(ValueError, match="Smoke"):
        evaluate(controls, lambda _: "", tmp_path / "failed")
