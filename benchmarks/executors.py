"""Execution strategies behind one interface so experience learning never depends on a particular engine.

An executor runs one task against the local model and returns the result row plus the steps that were
actually executed and verified. The experience journal, skill generalization and the learning experiment
consume only that pair, so they work with the schema-constrained loop (default, strongest development and
held-out evidence so far), the typed graph, or any later strategy.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import httpx

from .exec_compare import ACTION_SCHEMA, TASK_SECONDS, bound, make_ask
from .exec_engine import SCHEMA, PlanError, Step, parse_plan
from .exec_graph_run import run_graph
from .grounded import grounded_ask
from .live import Row
from .preflight import Deadline
from .sandbox import parse, run_task
from .sandbox_tasks import Task

Executor = Callable[[Task, httpx.Client, Row, str], tuple[Row, tuple[Step, ...]]]


def executed_steps(trace: list[Row], raw: list[str]) -> tuple[Step, ...]:
    """Steps the loop actually executed and verified, recovered by pairing each turn with its reply."""
    if len(trace) != len(raw):
        return ()
    out: list[Step] = []
    for rec, text in zip(trace, raw, strict=True):
        if rec.get("requested") or not rec.get("attempted"):
            continue
        if not (rec.get("executed") and rec.get("verified")):
            continue
        action = parse(text)
        if action[0] == "invalid" or action[0] == "request":
            continue
        out.append(Step(len(out) + 1, action[0], tuple(action[1:]), ()))
    return tuple(out)


def loop_executor(
    task: Task, client: httpx.Client, opts: Row, context: str = ""
) -> tuple[Row, tuple[Step, ...]]:
    raw: list[str] = []
    framed = replace(task, goal=context + task.goal) if context else task
    res = run_task(framed, bound(client, opts, ACTION_SCHEMA, 128, raw), "direct")
    res["task"] = task.name
    res["raw"] = raw
    return res, executed_steps(res["trace"], raw)


def graph_executor(
    task: Task, client: httpx.Client, opts: Row, context: str = ""
) -> tuple[Row, tuple[Step, ...]]:
    raw: list[str] = []
    plans: list[tuple[Step, ...]] = []
    inner = bound(client, opts, SCHEMA, 384, raw)

    def ask(prompt: str) -> Row:
        reply = inner(prompt)
        try:
            plans.append(parse_plan(str(reply["text"]))[0])
        except PlanError:
            plans.append(())
        return reply

    res = run_graph(task, ask, context, barrier=True)
    res["raw"] = raw
    final = next((p for p in reversed(plans) if p), ())
    return res, final


def grounded_executor(
    task: Task, client: httpx.Client, opts: Row, context: str = ""
) -> tuple[Row, tuple[Step, ...]]:
    """Schema loop whose arguments are resource ids from an authorized table; the kernel still decides."""
    raw: list[str] = []
    framed = replace(task, goal=context + task.goal) if context else task

    budget = Deadline(TASK_SECONDS)

    def model(prompt: str, schema: dict[str, Any]) -> Row:
        budget.check()
        return make_ask(client, opts, schema, 128, [])(prompt)

    res = run_task(framed, grounded_ask(task, model, raw), "direct")
    res["task"] = task.name
    res["raw"] = raw
    return res, executed_steps(res["trace"], raw)


EXECUTORS: dict[str, Executor] = {
    "loop": loop_executor,
    "graph": graph_executor,
    "grounded": grounded_executor,
}


def opts_pinned() -> dict[str, Any]:
    return dict(temperature=0, seed=42)
