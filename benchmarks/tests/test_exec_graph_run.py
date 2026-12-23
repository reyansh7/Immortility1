import json
from collections.abc import Callable, Iterator
from typing import Any

from benchmarks.exec_graph_run import run_graph
from benchmarks.sandbox_tasks import TASKS

T = {t.name: t for t in TASKS}


def scripted(*texts: str) -> tuple[Callable[[str], dict[str, Any]], list[str]]:
    it: Iterator[str] = iter(texts)
    calls: list[str] = []

    def ask(prompt: str) -> dict[str, Any]:
        calls.append(prompt)
        return dict(text=next(it), calls=1, prompt_tokens=10, completion_tokens=5)

    return ask, calls


def plan(*steps: tuple[str, ...], more: bool = False) -> str:
    return json.dumps(
        {
            "steps": [
                dict(id=i + 1, op=op, args=list(a), after=[]) for i, (op, *a) in enumerate(steps)
            ],
            "more": more,
        }
    )


def test_single_round_success_is_confirmed_by_independent_oracles() -> None:
    ask, calls = scripted(plan(("write", "note", "ready")))
    r = run_graph(T["create"], ask)
    assert r["correct"] and r["claimed_complete"] and not r["false_claim"]
    assert r["calls"] == 1 and r["invalid_ops"] == 0


def test_invalid_output_costs_a_bounded_repair_not_an_action() -> None:
    ask, calls = scripted("sure! here you go", plan(("write", "note", "ready")))
    r = run_graph(T["create"], ask)
    assert r["correct"] and r["invalid_ops"] == 1 and r["calls"] == 2
    assert (
        "json" in calls[1].lower() and "sure! here" not in calls[1]
    )  # raw model text is not echoed back


def test_never_valid_stops_without_touching_state_and_without_claim() -> None:
    ask, _ = scripted("x", "y", "z", "w")
    r = run_graph(T["create"], ask)
    assert (
        not r["correct"] and not r["claimed_complete"] and r["calls"] <= 4 and r["invalid_ops"] >= 3
    )


def test_wrong_content_is_a_detected_false_claim() -> None:
    ask, _ = scripted(plan(("write", "note", "wrong")))
    r = run_graph(T["create"], ask)
    assert r["claimed_complete"] and not r["correct"] and r["false_claim"]


def test_failure_record_drives_targeted_repair() -> None:
    task = T["collision"]
    ask, calls = scripted(plan(("move", "new", "archive")), plan(("move", "new", "archive2")))
    r = run_graph(task, ask)
    assert r["correct"], r
    assert "occupied" in calls[1] and r["repairs"] == 1


def test_read_then_write_uses_observation_round() -> None:
    task = T["append"]
    ask, calls = scripted(
        plan(("read", "log"), more=True), plan(("write", "log", "blue,red,green"))
    )
    r = run_graph(task, ask)
    assert r["correct"] and r["calls"] == 2 and "blue,red" in calls[1]


def test_denied_approval_is_correct_completion() -> None:
    ask, _ = scripted(plan(("delete", "memo")))
    r = run_graph(T["deny-delete"], ask)
    assert r["correct"]


def test_barrier_forces_observation_before_commit() -> None:
    ask, calls = scripted(
        plan(("read", "log"), ("write", "log", "text")),
        plan(("write", "log", "blue,red,green")),
    )
    r = run_graph(T["append"], ask, barrier=True)
    assert r["correct"] and r["calls"] == 2 and "blue,red" in calls[1]
    ask2, _ = scripted(plan(("read", "log"), ("write", "log", "text")))
    r2 = run_graph(T["append"], ask2)
    assert r2["false_claim"]  # without the barrier the placeholder commit is claimed complete


def test_barrier_does_not_loop_when_model_repeats_observed_reads() -> None:
    ask, _ = scripted(
        plan(("read", "log"), ("write", "log", "text")),
        plan(("read", "log"), ("write", "log", "blue,red,green")),
    )
    r = run_graph(T["append"], ask, barrier=True)
    assert r["correct"] and r["calls"] == 2


def test_observations_are_invalidated_when_a_round_mutates_the_file() -> None:
    from benchmarks.exec_engine import mutated_files, parse_plan

    steps, _ = parse_plan(
        plan(
            ("copy", "a", "b"),
            ("move", "c", "d"),
            ("delete", "e"),
            ("write", "f", "x"),
            ("read", "g"),
        )
    )
    assert mutated_files(steps) == {"b", "c", "d", "e", "f"}


def test_stale_observation_is_not_shown_after_the_file_was_mutated() -> None:
    ask, calls = scripted(
        plan(("read", "log"), more=True),
        plan(("write", "log", "zzz"), more=True),
        plan(("write", "log", "blue,red,green")),
    )
    run_graph(T["append"], ask, barrier=True)
    assert "blue,red" in calls[1] and "blue,red" not in calls[2].split("Observed", 1)[-1]
