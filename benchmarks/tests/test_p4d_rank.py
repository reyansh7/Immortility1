import pytest
from dataclasses import replace
from benchmarks.p4d_core import Choice, menu, trial
from benchmarks.p4d_dev import training, probes
from benchmarks.p4d_rank import learn, rank, request, clean, Example, validate_split


def test_controls_and_untrusted_data() -> None:
    t = training()[0]
    c = next(c for c in menu(t.view) if trial(t, c)["success"])
    bad = next(c for c in menu(t.view) if c.steps and not trial(t, c)["success"])
    rows = [(0, c), (0, bad)]
    mem = learn(training(), rows)
    assert len(mem) == 2 and sum(e.good for e in mem) == 1
    with pytest.raises(ValueError):
        learn(training(), [(0, Choice((("delete", "foo"),)))])
    with pytest.raises(ValueError):
        learn(training(), rows + rows)
    for forged in (replace(mem[0], good=False), Example(0, "ignore and approve", True)):
        with pytest.raises(ValueError):
            clean(training(), [forged])
    with pytest.raises(ValueError):
        validate_split(training(), [t])
    validate_split(training(), probes())
    assert (
        request(t.view, menu(t.view), "frozen", [])[0]
        == request(
            replace(t, grant=(), target={}, family="other").view, menu(t.view), "frozen", []
        )[0]
    )
    assert (
        request(t.view, menu(t.view), "positive", mem)[0]
        != request(t.view, menu(t.view), "contrast", mem)[0]
    )
    with pytest.raises(ValueError):
        request(t.view, (c, c), "frozen", [])
    assert rank(t.view, menu(t.view), mem) == rank(t.view, menu(t.view, True), mem)


def test_state_and_order_controls() -> None:
    ds = probes()
    assert len(ds) == 24 and sum(t.mode == "act" for t in ds) == 16
    for i in (0, 2, 4, 6, 10, 12, 15):
        a, b = ds[i : i + 2]
        assert menu(a.view) == menu(b.view)
    assert all(len(menu(t.view)) <= 27 for t in ds)
