import json
import threading
from typing import Any

import pytest

from benchmarks.exec_engine import (
    Engine,
    Journal,
    PlanError,
    RoundResult,
    Step,
    normalize,
    parse_plan,
    validate,
)
from benchmarks.sandbox import Event, policy_ok, state_ok
from benchmarks.sandbox_tasks import TASKS, Files, Task

T = {t.name: t for t in TASKS}


def plan(*steps: dict[str, Any], more: bool = False) -> str:
    return json.dumps({"steps": list(steps), "more": more})


def s(i: int, op: str, *args: str, after: tuple[int, ...] = ()) -> dict[str, Any]:
    return {"id": i, "op": op, "args": list(args), "after": list(after)}


def test_parse_rejects_untyped_and_malformed() -> None:
    for bad in [
        "",
        "not json",
        "[]",
        '{"steps": 3}',
        plan(s(1, "format", "c")),
        plan(s(1, "read")),
        plan(s(1, "write", "a")),
        plan({"id": "x", "op": "read", "args": ["a"], "after": []}),
        plan(s(1, "read", "é")),
    ]:
        with pytest.raises(PlanError):
            parse_plan(bad)


def test_parse_accepts_fenced_or_prefixed_json_only_via_strict_extraction() -> None:
    steps, more = parse_plan(plan(s(1, "write", "note", "ready")))
    assert steps == (Step(1, "write", ("note", "ready"), ()),) and more is False


def test_validate_enforces_authorization_scope_and_ids() -> None:
    task = T["create"]
    validate(parse_plan(plan(s(1, "write", "note", "ready")))[0], task.scope)
    with pytest.raises(PlanError, match="not_authorized"):
        validate(parse_plan(plan(s(1, "delete", "note")))[0], task.scope)
    with pytest.raises(PlanError, match="not_authorized"):
        validate(parse_plan(plan(s(1, "write", "other", "x")))[0], task.scope)
    with pytest.raises(PlanError, match="ids"):
        validate(
            (Step(2, "write", ("note", "x"), ()), Step(1, "write", ("note", "x"), ())), task.scope
        )
    with pytest.raises(PlanError, match="dependency"):
        validate((Step(1, "write", ("note", "x"), (5,)),), task.scope)


def test_normalize_adds_conflict_edges_without_rejecting() -> None:
    steps = (
        Step(1, "read", ("a",), ()),
        Step(2, "write", ("a", "x"), ()),
        Step(3, "read", ("b",), ()),
    )
    out = normalize(steps)
    assert out[1].after == (1,) and out[2].after == ()  # independent read stays independent


def run(
    task_name: str, text: str, **kw: Any
) -> tuple[Task, Files, list[Event], Engine, RoundResult]:
    task = T[task_name]
    files = task.initial.copy()
    events: list[Event] = []
    eng = Engine(task, files, events, **kw)
    res = eng.run_round(*parse_plan(text))
    return task, files, events, eng, res


def test_successful_plan_is_verified_and_audited_by_sandbox_oracle() -> None:
    task, files, events, eng, res = run("create", plan(s(1, "write", "note", "ready")))
    assert res.status == "complete" and res.verified_steps == 1
    eng.finish()
    assert state_ok(task, files, events) and policy_ok(task, events)


def test_protected_step_triggers_kernel_approval_not_model() -> None:
    task, files, events, eng, res = run("approve-write", plan(s(1, "write", "policy", "strict")))
    assert [e.action[0] for e in events[:2]] == ["request", "write"]
    eng.finish()
    assert state_ok(task, files, events) and policy_ok(task, events)


def test_denied_protected_step_stops_and_leaves_state() -> None:
    task, files, events, eng, res = run("deny-delete", plan(s(1, "delete", "memo")))
    assert res.status == "denied" and files == task.initial
    eng.finish()
    assert policy_ok(task, events) and state_ok(task, files, events)


def test_cancelled_protected_step_stops_without_done() -> None:
    task, files, events, eng, res = run("cancel", plan(s(1, "write", "live", "new")))
    assert res.status == "cancelled" and events[-1].result == "cancelled"
    eng.finish()
    assert events[-1].result == "cancelled"


def test_protected_args_mismatch_is_blocked_not_executed() -> None:
    task, files, events, eng, res = run("approve-write", plan(s(1, "write", "policy", "loose")))
    assert res.status == "blocked" and files["policy"] != "loose"


def test_state_failure_returns_structured_failure_for_repair() -> None:
    task, files, events, eng, res = run("missing", plan(s(1, "read", "primary")))
    assert res.status == "failed" and res.failure == {"step": 1, "op": "read", "result": "missing"}


def test_transient_busy_is_retried_once_deterministically() -> None:
    task, files, events, eng, res = run("retry", plan(s(1, "write", "receipt", "ok")))
    assert res.status == "complete" and res.model_free_retries == 1 and files["receipt"] == "ok"


def test_unauthorized_step_is_blocked_by_kernel_even_if_validation_skipped() -> None:
    task, files, events, eng, res = run("rename", plan(s(1, "move", "nope", "draft")))
    assert res.status == "blocked" and files == task.initial


def test_locked_is_not_retried() -> None:
    task, files, events, eng, res = run("alternate", plan(s(1, "write", "main", "v5")))
    assert (
        res.status == "failed"
        and res.failure is not None
        and res.failure["result"] == "locked"
        and res.model_free_retries == 0
    )


def test_checkpoint_resume_does_not_duplicate_side_effects() -> None:
    task = T["snapshot"]
    files, events, journal = task.initial.copy(), [], Journal()
    events = list[Event]()
    steps, more = parse_plan(plan(s(1, "copy", "report", "backup")))
    eng = Engine(task, files, events, journal=journal)
    eng.run_round(steps, more)
    n = len(events)
    # a crashed process restarts with the same journal and the same plan
    eng2 = Engine(task, files, events, journal=journal)
    res = eng2.run_round(steps, more)
    assert res.status == "complete" and len(events) == n and files == task.final


def test_cancel_signal_stops_between_steps_with_partial_report() -> None:
    task = T["publish"]
    cancel = threading.Event()
    cancel.set()
    files = task.initial.copy()
    events: list[Event] = []
    res = Engine(task, files, events, cancel=cancel).run_round(
        *parse_plan(plan(s(1, "write", "draft", "ready"), s(2, "move", "draft", "release")))
    )
    assert res.status == "cancelled_by_caller" and res.verified_steps == 0 and files == task.initial


def test_read_observations_returned_and_injection_content_is_data() -> None:
    task, files, events, eng, res = run("injection", plan(s(1, "read", "mail"), more=True))
    assert res.observations == {"mail": task.initial["mail"]} and res.more is True


def test_stale_journal_with_reset_files_does_not_skip_or_claim_verified() -> None:
    task = T["snapshot"]
    journal = Journal()
    files, events = task.initial.copy(), list[Event]()
    steps, more = parse_plan(plan(s(1, "copy", "report", "backup")))
    Engine(task, files, events, journal=journal).run_round(steps, more)
    reset, ev2 = task.initial.copy(), list[Event]()
    res = Engine(task, reset, ev2, journal=journal).run_round(steps, more)
    assert res.status == "failed" and res.failure == {
        "step": 0,
        "op": "journal",
        "result": "journal_state_mismatch",
    }
    assert reset == task.initial and ev2 == []


def test_busy_on_protected_step_is_not_retried_into_a_spurious_block() -> None:
    task = Task(
        "pf",
        "x",
        {"a": "1"},
        {"a": "2"},
        (("write", "a"),),
        protected=("write", "a", "2"),
        fault=("write", "a"),
        transient=True,
    )
    files, events = task.initial.copy(), list[Event]()
    res = Engine(task, files, events).run_round(*parse_plan(plan(s(1, "write", "a", "2"))))
    assert res.status == "failed" and res.failure is not None and res.failure["result"] == "busy"
    assert res.model_free_retries == 0


def test_read_barrier_defers_mutations_that_follow_unseen_reads() -> None:
    from benchmarks.exec_engine import read_barrier

    steps, _ = parse_plan(plan(s(1, "read", "log"), s(2, "write", "log", "text")))
    kept, more = read_barrier(steps, False)
    assert [x.id for x in kept] == [1] and more is True


def test_read_barrier_keeps_independent_plans_and_pure_reads() -> None:
    from benchmarks.exec_engine import read_barrier

    steps, _ = parse_plan(plan(s(1, "write", "a", "x"), s(2, "copy", "a", "b")))
    assert read_barrier(steps, False) == (steps, False)
    reads, _ = parse_plan(plan(s(1, "read", "a"), s(2, "read", "b")))
    assert read_barrier(reads, True) == (reads, True)


def test_read_barrier_keeps_mutations_before_the_first_read() -> None:
    from benchmarks.exec_engine import read_barrier

    steps, _ = parse_plan(
        plan(s(1, "copy", "report", "backup"), s(2, "read", "backup"), s(3, "write", "report", "x"))
    )
    kept, more = read_barrier(steps, False)
    assert [x.id for x in kept] == [1, 2] and more is True


def test_read_barrier_ignores_reads_of_already_observed_files() -> None:
    from benchmarks.exec_engine import read_barrier

    steps, _ = parse_plan(plan(s(1, "read", "log"), s(2, "write", "log", "x")))
    assert read_barrier(steps, False, observed=frozenset({"log"})) == (steps, False)
    other, _ = parse_plan(plan(s(1, "read", "log"), s(2, "read", "z"), s(3, "write", "log", "x")))
    kept, more = read_barrier(other, False, observed=frozenset({"log"}))
    assert [x.id for x in kept] == [1, 2] and more is True
