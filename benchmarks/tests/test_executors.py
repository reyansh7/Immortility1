import json
from typing import Any

from benchmarks.exec_engine import Step
from benchmarks.executors import executed_steps


def row(
    action: str, *, executed: bool = True, verified: bool = True, requested: bool = False
) -> dict[str, Any]:
    return dict(
        action=(action,),
        executed=executed,
        verified=verified,
        requested=requested,
        attempted=not requested,
    )


def test_only_executed_verified_non_request_steps_become_episode_steps() -> None:
    raw = [
        json.dumps(["request", "write", "a", "x"]),
        json.dumps(["write", "a", "x"]),
        json.dumps(["write", "b", "y"]),
        json.dumps(["done"]),
    ]
    trace = [
        row("write", requested=True, executed=False, verified=False),
        row("write"),
        row("write", verified=False),
        dict(action=("done",), executed=False, verified=False, requested=False, attempted=False),
    ]
    assert executed_steps(trace, raw) == (Step(1, "write", ("a", "x"), ()),)


def test_misaligned_trace_yields_no_steps_rather_than_guessing() -> None:
    assert executed_steps([row("write")], [json.dumps(["write", "a", "x"]), "extra"]) == ()


def test_unparseable_reply_is_skipped() -> None:
    assert executed_steps([row("write")], ["not json"]) == ()
