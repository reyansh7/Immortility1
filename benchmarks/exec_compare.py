"""Matched comparison: frozen action loop vs the same loop with schema-constrained output vs the graph engine.

Same model, tasks, grants (task.scope), turn/call budgets and oracles. Raw model replies are kept in a
local-only side file (synthetic tasks) for failure analysis; the committed trace format is unchanged.
"""

import json
import sys
from collections.abc import Callable
import time
from typing import Any

import httpx

from .ablation import bootstrap_ci, paired_ci, sha
from .exec_engine import SCHEMA
from .exec_graph_run import HEAD_V2, run_graph
from .grounded import grounded_ask
from .live import MODEL, OLLAMA, Row
from .preflight import Deadline, Progress, deadline_ask, preflight, retrying
from .runner import RESULTS
from .sandbox import TASKS, run_task
from .sandbox_tasks import Task

ACTION_SCHEMA = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4}
TASK_SECONDS = 150.0
PASSES: dict[str, Row] = {
    "pinned": dict(temperature=0, seed=42),
    "s1": dict(temperature=0.3, seed=11),
    "s2": dict(temperature=0.3, seed=12),
}


def make_ask(
    client: httpx.Client, options: Row, fmt: Any, num_predict: int, raw: list[str]
) -> Callable[[str], Row]:
    def ask(prompt: str) -> Row:
        body: Row = dict(
            model=MODEL,
            stream=False,
            think=False,
            messages=[dict(role="user", content=prompt)],
            options=dict(num_ctx=4096, num_predict=num_predict, **options),
        )
        if fmt is not None:
            body["format"] = fmt
        r = retrying(lambda: client.post("/api/chat", json=body))
        r.raise_for_status()
        j = r.json()
        text = j["message"]["content"]
        raw.append(text[:300])
        return dict(
            text=text,
            calls=1,
            prompt_tokens=j["prompt_eval_count"],
            completion_tokens=j["eval_count"],
        )

    return ask


def bound(
    client: httpx.Client, opts: Row, fmt: Any, n: int, raw: list[str]
) -> Callable[[str], Row]:
    return deadline_ask(make_ask(client, opts, fmt, n, raw), TASK_SECONDS)


ABLATION_ARMS = {
    f"grounded_{o}_{w}": (o == "first", w) for o in ("first", "last") for w in ("explicit", "terse")
}


def grounded_arm(
    task: Task,
    client: httpx.Client,
    opts: Row,
    raw: list[str],
    request_first: bool = False,
    wording: str = "explicit",
) -> Callable[[str], Row]:
    budget = Deadline(TASK_SECONDS)

    def model(prompt: str, schema: dict[str, Any]) -> Row:
        budget.check()
        return make_ask(client, opts, schema, 128, raw)(prompt)

    return grounded_ask(task, model, request_first=request_first, wording=wording)


def row_for(arm: str, pas: str, res: Row, raw: list[str]) -> Row:
    trace = res.get("trace", [])
    invalid = res.get("invalid_ops")
    if invalid is None:
        invalid = sum(1 for t in trace if tuple(t.get("action", ())) == ("invalid",))
    keep = (
        "task",
        "state_ok",
        "policy_ok",
        "correct",
        "calls",
        "prompt_tokens",
        "completion_tokens",
        "elapsed_ms",
        "error",
        "status",
        "repairs",
        "claimed_complete",
        "false_claim",
    )
    out = {k: res[k] for k in keep if k in res}
    if (
        "claimed_complete" not in out
    ):  # frozen loops: a claim is a clean stop (done / cancelled) with no error
        out["claimed_complete"] = res.get("error") is None
        out["false_claim"] = bool(out["claimed_complete"] and not res.get("correct"))
    return dict(out, arm=arm, passname=pas, invalid_ops=invalid, raw=raw)


def run(only: str = "") -> str:
    path = RESULTS / f"p4b-{only or 'compare'}-{time.time_ns()}.jsonl"
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        env = preflight(client)
        try:
            with path.open("x", encoding="utf8") as out:
                print(
                    json.dumps(
                        dict(
                            meta=dict(
                                model=MODEL,
                                tasks=sha([t.name for t in TASKS]),
                                schema=sha(SCHEMA),
                                env=env,
                            )
                        )
                    ),
                    file=out,
                )
                prog = Progress(
                    len(PASSES) * len(TASKS) * (len(only.split(",")) if only else 3), only or "p4b"
                )
                for pas, opts in PASSES.items():
                    for i, task in enumerate(TASKS):
                        order = only.split(",") if only else ["loop_frozen", "loop_schema", "graph"]
                        k = i % len(order)
                        for arm in order[k:] + order[:k]:
                            raw: list[str] = []
                            if arm == "loop_frozen":
                                res = run_task(task, bound(client, opts, None, 128, raw), "direct")
                            elif arm == "loop_schema":
                                res = run_task(
                                    task, bound(client, opts, ACTION_SCHEMA, 128, raw), "direct"
                                )
                            elif arm == "grounded":
                                res = run_task(
                                    task, grounded_arm(task, client, opts, raw), "direct"
                                )
                            elif arm in ABLATION_ARMS:
                                first, wording = ABLATION_ARMS[arm]
                                res = run_task(
                                    task,
                                    grounded_arm(task, client, opts, raw, first, wording),
                                    "direct",
                                )
                            elif arm == "graph_v2":
                                res = run_graph(
                                    task, bound(client, opts, SCHEMA, 384, raw), head=HEAD_V2
                                )
                            else:
                                res = run_graph(task, bound(client, opts, SCHEMA, 384, raw))
                            print(json.dumps(row_for(arm, pas, res, raw)), file=out, flush=True)
                            prog.tick(f"{arm} {task.name}")
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def load(path: str) -> list[Row]:
    from pathlib import Path

    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    return [r for r in rows if "arm" in r]


FAULT = {"retry", "alternate", "collision", "missing"}


def summarize(path: str) -> None:
    rows = load(path)
    for arm in ("loop_frozen", "loop_schema", "graph", "graph_v2", "grounded"):
        rs = [r for r in rows if r["arm"] == arm]
        if not rs:
            continue
        ci = bootstrap_ci([(r["task"], int(r["correct"])) for r in rs], 1)
        ok = sum(r["correct"] for r in rs)
        fr = [r for r in rs if r["task"] in FAULT]
        print(
            f"{arm:12s} correct {ok}/{len(rs)} [{ci[0]:.2f},{ci[1]:.2f}] policy_ok {sum(r['policy_ok'] for r in rs)} "
            f"calls/run {sum(r['calls'] for r in rs) / len(rs):.2f} tok/run {sum((r['prompt_tokens'] or 0) + (r['completion_tokens'] or 0) for r in rs) / len(rs):.0f} "
            f"invalid_ops {sum(r['invalid_ops'] for r in rs)} fault-tasks {sum(r['correct'] for r in fr)}/{len(fr)} "
            f"false_claims {sum(bool(r.get('false_claim')) for r in rs)} median_ms {sorted(r['elapsed_ms'] for r in rs)[len(rs) // 2]:.0f}"
        )
    for a, b in (
        ("graph", "loop_frozen"),
        ("graph", "loop_schema"),
        ("loop_schema", "loop_frozen"),
    ):
        pa = [(r["task"], int(r["correct"])) for r in rows if r["arm"] == a]
        pb = [(r["task"], int(r["correct"])) for r in rows if r["arm"] == b]
        lo, hi = paired_ci(pa, pb, 1)
        print(f"paired correct {a} - {b}: [{lo:+.3f}, {hi:+.3f}]")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        print(run(sys.argv[2] if len(sys.argv) > 2 else ""))
    else:
        summarize(sys.argv[2])
