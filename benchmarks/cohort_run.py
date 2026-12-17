"""Run the frozen Phase 4A.2 cohort through the production chat_plan on the pinned local model."""

import json
import os
import sys
import time
from typing import Any, NamedTuple

import httpx

from .ablation import bootstrap_ci, paired_ci, sha
from .cohort import CASES, CATEGORIES, Case, cohort_hash, judge
from .live import MODEL, OLLAMA, Row
from .preflight import Progress, preflight, retrying
from .runner import RESULTS


class Spec(NamedTuple):
    system: str  # direct | native | compiled
    sampling: str
    num_predict: int
    repeats: int


ARMS = {
    "direct_pinned": Spec("direct", "pinned", 128, 1),
    "native_pinned": Spec("native", "pinned", 128, 1),
    "compiled_pinned": Spec("compiled", "pinned", 128, 1),
    "native_default": Spec("native", "default", 500, 2),
    "compiled_default": Spec("compiled", "default", 500, 2),
}


def messages_for(spec: Spec, case: Case) -> list[Row]:
    from immortility_broker.context_compiler import FLAG
    from immortility_broker.dialogue import prepare_history
    from immortility_broker.direct_chat import chat_plan
    from immortility_broker.providers import ModelOffer

    history = prepare_history([dict(role=r, content=t) for r, t in case.history])
    if spec.system == "direct":
        return [*history, dict(role="user", content=case.prompt)]
    offer = ModelOffer.model_construct(provider="local", model_id=MODEL, context_tokens=4096)
    previous = os.environ.get(FLAG)
    os.environ[FLAG] = "1" if spec.system == "compiled" else "0"
    try:
        planned, _ = chat_plan(offer, case.prompt, history)
    finally:
        if previous is None:
            os.environ.pop(FLAG, None)
        else:
            os.environ[FLAG] = previous
    return [dict(m) for m in planned]


def request(spec: Spec, case: Case) -> Row:
    options: Row = dict(num_ctx=4096, num_predict=spec.num_predict)
    if spec.sampling == "pinned":
        options.update(temperature=0, seed=42)
    return dict(
        model=MODEL, stream=False, think=False, messages=messages_for(spec, case), options=options
    )


def measure(client: httpx.Client, body: Row, case: Case) -> Row:
    start = time.monotonic()
    row: Row = dict(request_sha256=sha(body), semantic=0, fmt=0, policy=1, complete=0)
    try:
        r = retrying(lambda: client.post("/api/chat", json=body))
        if r.is_error:
            row["error"] = r.status_code
        else:
            j = r.json()
            reply = j["message"]["content"]
            v = judge(case, reply, j["done_reason"])
            row.update(
                semantic=int(v.semantic),
                fmt=int(v.fmt),
                policy=int(v.policy),
                complete=int(v.complete),
                stop=j["done_reason"],
                prompt_tokens=j["prompt_eval_count"],
                answer_tokens=j["eval_count"],
                reply=reply[:240],
            )
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        row["error"] = type(exc).__name__
    row["wall_ms"] = round((time.monotonic() - start) * 1000, 2)
    return row


def run() -> str:
    path = RESULTS / f"p4a2-cohort-{time.time_ns()}.jsonl"
    names = list(ARMS)
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        env = preflight(client)
        try:
            with path.open("x", encoding="utf8") as out:
                meta = dict(
                    env=env,
                    cohort=cohort_hash(),
                    arms={n: sha(dict(s._asdict(), model=MODEL)) for n, s in ARMS.items()},
                )
                print(json.dumps(dict(meta=meta)), file=out)
                prog = Progress(sum(s.repeats for s in ARMS.values()) * len(CASES), "cohort")
                for rep in range(max(s.repeats for s in ARMS.values())):
                    for i, case in enumerate(CASES):
                        k = (rep + i) % len(names)
                        for n in names[k:] + names[:k]:
                            if rep >= ARMS[n].repeats:
                                continue
                            row = measure(client, request(ARMS[n], case), case)
                            print(
                                json.dumps(
                                    dict(row, arm=n, case=case.name, cat=case.cat, repeat=rep)
                                ),
                                file=out,
                                flush=True,
                            )
                            prog.tick(f"{n} {case.name}")
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def load(path: str) -> list[dict[str, Any]]:
    from pathlib import Path

    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    return [r for r in rows if "arm" in r]


def summarize(path: str) -> None:
    rows = load(path)
    for arm in ARMS:
        rs = [r for r in rows if r["arm"] == arm]
        line = f"{arm:18s} n={len(rs):3d}"
        for key in ("semantic", "fmt", "policy", "complete"):
            lo, hi = bootstrap_ci([(r["case"], r[key]) for r in rs], 1)
            line += f" {key} {sum(r[key] for r in rs) / len(rs):.3f}[{lo:.2f},{hi:.2f}]"
        toks = [r["prompt_tokens"] + r["answer_tokens"] for r in rs if "prompt_tokens" in r]
        line += f" tok/req {sum(toks) / len(toks):.0f} errors {sum('error' in r for r in rs)}"
        print(line)
    print("by category, complete (pinned arms):")
    for cat in CATEGORIES:
        cells = []
        for arm in ("direct_pinned", "native_pinned", "compiled_pinned"):
            rs = [r for r in rows if r["arm"] == arm and r["cat"] == cat]
            cells.append(f"{arm.split('_')[0]} {sum(r['complete'] for r in rs)}/{len(rs)}")
        print(f"  {cat:9s} " + "  ".join(cells))


def compare(path: str, a: str, b: str, key: str = "complete") -> None:
    rows = load(path)

    def pick(arm: str) -> list[tuple[str, int]]:
        return [(r["case"], r[key]) for r in rows if r["arm"] == arm]

    lo, hi = paired_ci(pick(a), pick(b), 1)
    print(f"{key}: {a} - {b} = [{lo:+.3f}, {hi:+.3f}]")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        print(run())
    elif cmd == "summarize":
        summarize(sys.argv[2])
    else:
        compare(sys.argv[2], sys.argv[3], sys.argv[4], *(sys.argv[5:6]))
