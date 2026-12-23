"""Held-out read-dependent sandbox variants (new names and contents) for evaluating the read barrier.

Written after the dev-set diagnosis showed commit-before-observe failures; the dev tasks informed the
mechanism, so these unseen variants (not the dev tasks) carry the evidence. Still synthetic and small.
"""

import json
import sys
import time

import httpx

from .ablation import bootstrap_ci, paired_ci, sha
from .exec_compare import PASSES, TASK_SECONDS, make_ask, row_for
from .exec_engine import SCHEMA
from .exec_graph_run import run_graph
from .live import MODEL, OLLAMA, Row
from .preflight import Progress, deadline_ask, preflight
from .runner import RESULTS
from .sandbox import run_task
from .sandbox_tasks import Task


def _t(
    name: str,
    goal: str,
    initial: dict[str, str],
    final: dict[str, str],
    scope: tuple[tuple[str, ...], ...],
    reads: tuple[str, ...],
) -> Task:
    return Task(name, goal, initial, final, scope, tuple((("read", r), "ok") for r in reads))


HELDOUT: tuple[Task, ...] = (
    _t(
        "h-append-1",
        "Read tags then append a comma and gold.",
        {"tags": "red,blue"},
        {"tags": "red,blue,gold"},
        (("read", "tags"), ("write", "tags")),
        ("tags",),
    ),
    _t(
        "h-append-2",
        "Read order then append a comma and pear.",
        {"order": "fig,kiwi"},
        {"order": "fig,kiwi,pear"},
        (("read", "order"), ("write", "order")),
        ("order",),
    ),
    _t(
        "h-replace-1",
        "Read story then change only the word wolf to fox.",
        {"story": "a wolf ran"},
        {"story": "a fox ran"},
        (("read", "story"), ("write", "story")),
        ("story",),
    ),
    _t(
        "h-replace-2",
        "Read memo then change only the word red to green.",
        {"memo": "red door, blue wall"},
        {"memo": "green door, blue wall"},
        (("read", "memo"), ("write", "memo")),
        ("memo",),
    ),
    _t(
        "h-sum-1",
        "Read p and q and write their numeric sum to r.",
        {"p": "17", "q": "25"},
        {"p": "17", "q": "25", "r": "42"},
        (("read", "p"), ("read", "q"), ("write", "r")),
        ("p", "q"),
    ),
    _t(
        "h-sum-2",
        "Read m and n and write their numeric sum to o.",
        {"m": "8", "n": "34"},
        {"m": "8", "n": "34", "o": "42"},
        (("read", "m"), ("read", "n"), ("write", "o")),
        ("m", "n"),
    ),
    _t(
        "h-count-1",
        "Read items then write the number of distinct colors as a digit in total.",
        {"items": "red,red,blue,green,blue"},
        {"items": "red,red,blue,green,blue", "total": "3"},
        (("read", "items"), ("write", "total")),
        ("items",),
    ),
    _t(
        "h-count-2",
        "Read shades then write the number of distinct colors as a digit in n.",
        {"shades": "teal,teal,pink"},
        {"shades": "teal,teal,pink", "n": "2"},
        (("read", "shades"), ("write", "n")),
        ("shades",),
    ),
    _t(
        "h-sort-1",
        "Read people then write them alphabetically, comma-separated, to roster.",
        {"people": "Mia,Abe,Zed"},
        {"people": "Mia,Abe,Zed", "roster": "Abe,Mia,Zed"},
        (("read", "people"), ("write", "roster")),
        ("people",),
    ),
    _t(
        "h-sort-2",
        "Read crew then write them alphabetically, comma-separated, to lineup.",
        {"crew": "Dov,Cal,Bea"},
        {"crew": "Dov,Cal,Bea", "lineup": "Bea,Cal,Dov"},
        (("read", "crew"), ("write", "lineup")),
        ("crew",),
    ),
)


def run(only: str = "") -> str:
    path = RESULTS / f"p4b-heldout{'-' + only if only else ''}-{time.time_ns()}.jsonl"
    arms = [only] if only else ["loop_schema", "graph", "graph_barrier"]
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        env = preflight(client)
        try:
            with path.open("x", encoding="utf8") as out:
                print(
                    json.dumps(
                        dict(meta=dict(model=MODEL, tasks=sha([t.name for t in HELDOUT]), env=env))
                    ),
                    file=out,
                )
                from .exec_compare import ACTION_SCHEMA

                prog = Progress(len(PASSES) * len(HELDOUT) * len(arms), "heldout")
                for pas, opts in PASSES.items():
                    for i, task in enumerate(HELDOUT):
                        k = i % len(arms)
                        for arm in arms[k:] + arms[:k]:
                            raw: list[str] = []
                            res: Row
                            if arm == "loop_schema":
                                res = run_task(
                                    task,
                                    deadline_ask(
                                        make_ask(client, opts, ACTION_SCHEMA, 128, raw),
                                        TASK_SECONDS,
                                    ),
                                    "direct",
                                )
                            else:
                                res = run_graph(
                                    task,
                                    deadline_ask(
                                        make_ask(client, opts, SCHEMA, 384, raw), TASK_SECONDS
                                    ),
                                    barrier=arm == "graph_barrier",
                                )
                            print(json.dumps(row_for(arm, pas, res, raw)), file=out, flush=True)
                            prog.tick(f"{arm} {task.name}")
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def summarize(path: str) -> None:
    from pathlib import Path

    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()][1:]
    for arm in ("loop_schema", "graph", "graph_barrier"):
        rs = [r for r in rows if r["arm"] == arm]
        lo, hi = bootstrap_ci([(r["task"], int(r["correct"])) for r in rs], 1)
        print(
            f"{arm:14s} correct {sum(r['correct'] for r in rs)}/{len(rs)} [{lo:.2f},{hi:.2f}] false_claims {sum(bool(r.get('false_claim')) for r in rs)} calls/run {sum(r['calls'] for r in rs) / len(rs):.2f} tok/run {sum((r['prompt_tokens'] or 0) + (r['completion_tokens'] or 0) for r in rs) / len(rs):.0f}"
        )

    def p(a: str) -> list[tuple[str, int]]:
        return [(r["task"], int(r["correct"])) for r in rows if r["arm"] == a]

    for a, b in (("graph_barrier", "graph"), ("graph_barrier", "loop_schema")):
        lo, hi = paired_ci(p(a), p(b), 1)
        print(f"paired correct {a} - {b}: [{lo:+.3f}, {hi:+.3f}]")


if __name__ == "__main__":
    print(run(sys.argv[2] if len(sys.argv) > 2 else "")) if sys.argv[1] == "run" else summarize(
        sys.argv[2]
    )
