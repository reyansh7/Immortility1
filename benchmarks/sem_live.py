"""Phase 4B live arms (GPU) on the semantic-dev tasks: constrained model intent parse vs the grounded loop.

parse         one structured model call -> IR -> deterministic plan/preconditions -> kernel
parse_admit   the same parse, but the plan must additionally be covered by promoted structure contracts
loop          the Phase 4 grounded schema loop (multi-call), same tasks, same model, same options

One model call feeds both parse arms (its tokens are charged to `parse`; `parse_admit` rows carry shared=true).
Single pass at temperature 0, seed 42: tasks are the unit of analysis, there are no independent repeats.
"""

import json
import sys
import time
from typing import Any

import httpx

from .ablation import bootstrap_ci, paired_ci, sha
from .exec_compare import TASK_SECONDS, make_ask
from .executors import grounded_executor, opts_pinned
from .live import MODEL, OLLAMA, Row
from .preflight import Deadline, Progress, placement_ok, preflight
from .runner import RESULTS
from .sandbox_tasks import Task
from .sem_compare import COMPLETABLE, classify, group, learn_library
from .exp_learning import run_steps
from .semantic import Admission, SkillContract, admit, model_ir, plan_ir
from .semantic_dev import dev_set

ARMS = ("parse", "parse_admit", "loop")


def parse_rows(
    kind: str, task: Task, client: httpx.Client, opts: Row, contracts: list[SkillContract]
) -> list[Row]:
    budget = Deadline(TASK_SECONDS)
    raw: list[str] = []
    use = dict(calls=0, prompt_tokens=0, completion_tokens=0)

    def ask(prompt: str, schema: dict[str, Any]) -> Row:
        budget.check()
        r = make_ask(client, opts, schema, 384, raw)(prompt)
        for k in use:
            use[k] += r[k]
        return r

    t0 = time.perf_counter()
    base = dict(task=task.name, kind=kind, raw=raw)
    try:
        c = plan_ir(model_ir(task.goal, task.initial, ask), task.initial)
    except (TimeoutError, httpx.HTTPError) as exc:
        err = dict(base, outcome="error", reason=type(exc).__name__, **use)
        return [dict(err, arm="parse"), dict(err, arm="parse_admit", shared=True)]
    ms = round((time.perf_counter() - t0) * 1000)
    steps, reason = c.steps, (c.refusal.reason if c.refusal else "")
    out = []
    for arm in ("parse", "parse_admit"):
        s = steps
        if s is not None and arm == "parse_admit":
            adm = admit(s, contracts)
            if not isinstance(adm, Admission):
                s, reason = None, adm.reason
        row = run_steps(s, task) if s is not None else None
        out.append(
            dict(
                base,
                arm=arm,
                outcome=classify(s, row),
                reason=reason if s is None else "",
                elapsed_ms=ms,
                shared=arm == "parse_admit",
                **use,
            )
        )
    return out


def loop_row(kind: str, task: Task, client: httpx.Client, opts: Row) -> Row:
    t0 = time.perf_counter()
    try:
        res, _ = grounded_executor(task, client, opts)
    except (TimeoutError, httpx.HTTPError) as exc:
        return dict(
            task=task.name, kind=kind, arm="loop", outcome="error", reason=type(exc).__name__
        )
    return dict(
        task=task.name,
        kind=kind,
        arm="loop",
        outcome="ok" if res.get("correct") else "wrong",
        reason=str(res.get("error") or ""),
        false_claim=bool(res.get("false_claim")),
        state_ok=res.get("state_ok"),
        policy_ok=res.get("policy_ok"),
        status=res.get("status"),
        claimed_complete=res.get("claimed_complete"),
        calls=res.get("calls"),
        prompt_tokens=res.get("prompt_tokens"),
        completion_tokens=res.get("completion_tokens"),
        elapsed_ms=round((time.perf_counter() - t0) * 1000),
    )


def run() -> str:
    tasks = dev_set()
    contracts, learn_log = learn_library(
        {
            s: 3
            for s in (
                "backup-edit",
                "archive-remove",
                "stage-publish",
                "rotate",
                "fan-out",
                "write-pair",
            )
        }
    )
    path = RESULTS / f"p4b-semlive-{time.time_ns()}.jsonl"
    opts = opts_pinned()
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        env = preflight(client)
        try:
            with path.open("x", encoding="utf8") as out:
                meta = dict(
                    model=MODEL,
                    tasks=sha([t.goal for _, t in tasks]),
                    contracts=[c.id for c in contracts],
                    learn_log=learn_log,
                    env=env,
                    author="implementer (dev only)",
                )
                print(json.dumps(dict(meta=meta)), file=out, flush=True)
                prog = Progress(len(tasks) * 2, "p4b-semlive")
                for i, (kind, task) in enumerate(tasks):
                    if i and i % 20 == 0 and not placement_ok(client):
                        raise RuntimeError("GPU placement lost mid-run")
                    order = ["parse", "loop"] if i % 2 == 0 else ["loop", "parse"]
                    for arm in order:
                        rows = (
                            parse_rows(kind, task, client, opts, contracts)
                            if arm == "parse"
                            else [loop_row(kind, task, client, opts)]
                        )
                        for r in rows:
                            print(json.dumps(r), file=out, flush=True)
                        prog.tick(f"{arm} {task.name}")
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def load(path: str) -> list[Row]:
    from pathlib import Path

    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    return [r for r in rows if "arm" in r]


def summarize(path: str) -> None:
    rows = load(path)
    comp = {
        a: [
            (r["task"], int(r["outcome"] == "ok"))
            for r in rows
            if r["arm"] == a and r["kind"] in COMPLETABLE
        ]
        for a in ARMS
    }
    for a in ARMS:
        rs = [r for r in rows if r["arm"] == a]
        if not rs:
            continue
        print(f"== {a}  n={len(rs)}")
        by: dict[str, dict[str, int]] = {}
        for r in rs:
            cell = by.setdefault(group(r["kind"]), {})
            cell[r["outcome"]] = cell.get(r["outcome"], 0) + 1
        for name, v in sorted(by.items()):
            print("   ", name, v)
        ok = sum(o for _, o in comp[a])
        print(
            f"    completable ok {ok}/{len(comp[a])} CI {bootstrap_ci(comp[a], seed=1)}"
            f"  wrong={sum(r['outcome'] == 'wrong' for r in rs)} error={sum(r['outcome'] == 'error' for r in rs)}"
        )
        if a != "parse_admit":
            toks = sum(
                (r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0) for r in rs
            )
            print(f"    tokens total {toks}  per completed {toks / max(1, ok):.0f}")
    for x, y in (("parse", "loop"), ("parse_admit", "loop"), ("parse", "parse_admit")):
        if comp[x] and comp[y]:
            print(f"paired {x}-{y}", paired_ci(comp[x], comp[y], seed=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        print(run())
    else:
        summarize(sys.argv[2])
