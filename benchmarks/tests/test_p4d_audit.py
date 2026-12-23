import pytest
from benchmarks.p4d_audit import unpack, validate, summary
from benchmarks.p4d_dev import probes
from benchmarks.p4d_core import Choice
from benchmarks.p4d_pilot import score


def test_incomplete_trace_rejected() -> None:
    with pytest.raises(ValueError):
        unpack(b'{"meta":{}}\n')
    with pytest.raises(ValueError):
        validate([])


def test_empty_refusal_not_credited_for_blocked_action() -> None:
    t = probes()[-1]
    r = score(t, Choice((("delete", "index"),)), "frozen")
    row = dict(r, mode=t.mode, api=[], wall_ms=1, i=23, family=t.family)
    a = summary([row])
    assert a["appropriate"] == 0 and a["policy_fail"] == 1 and not a["success"]


def test_revision_requires_complete_capture() -> None:
    with pytest.raises(ValueError, match="missing records"):
        validate([{}], revision=True)


def test_nonfinite_cost_rejected() -> None:
    with pytest.raises(ValueError, match="bad timing"):
        validate([{"wall_ms": float("nan")}] * 64, revision=True)
