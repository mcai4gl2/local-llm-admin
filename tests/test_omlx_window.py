import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("window", Path("experiments/omlx/window.py"))
assert spec and spec.loader
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


def test_window() -> None:
    assert len(set(w.prompt(n, i, False) for n in (4096, 32768) for i in range(5))) == 10
    assert w.prompt(4096, 1, True) != w.prompt(4096, 1, False)
    w.guard(1, 7, [1, 1, 2, 3], 1, 1, 1, 33)
    for index, value in enumerate([2, 5, [0, 1, 2, 3], 6, 2, 0, 35]):
        args = [1, 7, [0], 1, 1, 1, 32]
        args[index] = value
        with pytest.raises(RuntimeError):
            w.guard(*args)


def test_restore_after_failure() -> None:
    seen = []
    with pytest.raises(TimeoutError):
        with w.recovery(lambda: seen.append(True)):
            raise TimeoutError
    assert seen == [True]


def test_boundary() -> None:
    assert w.budgets(262000) == (144, 145)
    with pytest.raises(ValueError):
        w.budgets(None)
    assert not w.refused(200, "context")
    assert not w.refused(400, "invalid authorization")
    assert not w.refused(400, "prefill_memory_exceeded: reduce context")
    assert w.refused(400, "context_length_exceeded")


def test_qualification() -> None:
    assert w.exact_json('{"a":1}', {"a": 1})
    assert not w.exact_json('{"a":1,"a":1}', {"a": 1})
    assert not w.exact_json("missing", {"a": 1})
    assert not w.exact_json('{"a":1,"b":2}', {"a": 1})


def test_edited_line_and_changed_prefix() -> None:
    assert w.matches("changed", "beta = 782", None)
    assert not w.matches("changed", "beta = 382", None)
    assert not w.matches("restart", "b e t a = 382", None)
    assert not w.matches("uncached", "beta = 3 82", None)
    assert w.matches("131072", "alpha=382", None)
    assert w.matches("control", "READY", None)
    assert not w.matches("control", "READY and more", None)


def test_manifest() -> None:
    import hashlib
    import json

    manifest = json.loads(Path("experiments/omlx/manifest.json").read_text())
    assert len(manifest) == 23
    for size, count in (
        (256, 217),
        (4096, 4058),
        (32768, 32731),
        (131072, 131036),
        (262016, 261980),
    ):
        for index in range(5 if size in (4096, 32768) else 1):
            for repeat in [False, True] if size in (4096, 32768) else [False]:
                digest = hashlib.sha256(w.prompt(size, index, repeat).encode()).hexdigest()
                assert manifest[digest]["count"] == count
