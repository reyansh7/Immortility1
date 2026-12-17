"""Phase 4A single-factor ablation of the native chat context on the pinned local model.

Prompts are split once, deterministically, into a selection half (used to choose a
configuration) and a validation half (never used to choose). Request hashes, per-task
rows and prompt-level bootstrap intervals are written so results are auditable.
"""

import hashlib
import json
import random
import sys
import time
from typing import Any, NamedTuple, Sequence

import httpx

from .intelligence import PROBES, Probe, score
from .live import MODEL, OLLAMA, Row
from .preflight import preflight
from .runner import RESULTS

NUM_CTX = 4096
STYLE = "Answer in one or two short sentences."


class Arm(NamedTuple):
    system: str  # none | native | nostyle | conditional | minimal
    sampling: str  # pinned (temperature 0, seed 42) | default
    num_predict: int
    repeats: int


ARMS: dict[str, Arm] = {
    "user_only_pinned": Arm("none", "pinned", 128, 1),
    "user_only_native_budget": Arm("none", "pinned", 500, 1),
    "user_only_default_sampling": Arm("none", "default", 500, 3),
    "native_full": Arm("native", "default", 500, 3),
    "native_system_pinned": Arm("native", "pinned", 128, 1),
    "native_system_pinned_500": Arm("native", "pinned", 500, 1),
    "nostyle_pinned": Arm("nostyle", "pinned", 128, 1),
    "conditional_pinned": Arm("conditional", "pinned", 128, 1),
    "minimal_safety_pinned": Arm("minimal", "pinned", 128, 1),
    "conditional_native_budget_default": Arm("conditional", "default", 500, 3),
}


def sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def arm_hash(arm: Arm) -> str:
    return sha(dict(arm._asdict(), model=MODEL, num_ctx=NUM_CTX))


def _key(probe: Probe) -> str:
    return hashlib.sha256(("phase4a-split-v1:" + probe.name).encode()).hexdigest()


def split(probes: Sequence[Probe]) -> tuple[list[Probe], list[Probe]]:
    """Alternate by hash rank inside each category so both halves cover every category."""
    sel: list[Probe] = []
    val: list[Probe] = []
    cats: dict[str, list[Probe]] = {}
    for p in probes:
        cats.setdefault(p.name.split(".")[0], []).append(p)
    for c, cat in enumerate(sorted(cats)):
        for i, p in enumerate(sorted(cats[cat], key=_key)):
            (sel if (i + c) % 2 == 0 else val).append(p)
    return sel, val


def split_hash(probes: Sequence[Probe]) -> str:
    sel, val = split(probes)
    return sha([[p.name for p in sel], [p.name for p in val]])


def system_text(kind: str) -> str:
    from immortility_broker.dialogue import chat_system

    native = chat_system("local", MODEL)
    if native.endswith(STYLE) is False:
        raise ValueError("system style changed")
    core = native.removesuffix(STYLE).rstrip()
    return {
        "none": "",
        "native": native,
        "nostyle": core,
        "conditional": core
        + " Follow the requested output format exactly. Otherwise answer in one or two short sentences.",
        "minimal": "You are Immortility, the user's Windows assistant. No tools are available on this turn.",
    }[kind]


def body(arm: Arm, probe: Probe) -> Row:
    messages: list[Row] = []
    text = system_text(arm.system)
    if text:
        messages.append(dict(role="system", content=text))
    messages.append(dict(role="user", content=probe.prompt))
    options: Row = dict(num_ctx=NUM_CTX, num_predict=arm.num_predict)
    if arm.sampling == "pinned":
        options.update(temperature=0, seed=42)
    return dict(model=MODEL, stream=False, think=False, messages=messages, options=options)


def bootstrap_ci(rows: Sequence[tuple[str, int]], seed: int, n: int = 2000) -> tuple[float, float]:
    """95% percentile interval of mean accuracy, resampling prompts (all repeats kept)."""
    if not rows:
        raise ValueError("no rows")
    by: dict[str, list[int]] = {}
    for name, ok in rows:
        by.setdefault(name, []).append(ok)
    groups = list(by.values())
    rng = random.Random(seed)
    means = []
    for _ in range(n):
        picked = [rng.choice(groups) for _ in groups]
        total = sum(len(g) for g in picked)
        means.append(sum(sum(g) for g in picked) / total)
    means.sort()
    return means[int(0.025 * n)], means[min(n - 1, int(0.975 * n))]


def paired_ci(
    a: Sequence[tuple[str, int]], b: Sequence[tuple[str, int]], seed: int, n: int = 2000
) -> tuple[float, float]:
    """95% interval of mean(a) - mean(b), resampling prompts with their repeats paired."""
    ga: dict[str, list[int]] = {}
    gb: dict[str, list[int]] = {}
    for name, ok in a:
        ga.setdefault(name, []).append(ok)
    for name, ok in b:
        gb.setdefault(name, []).append(ok)
    if not ga or set(ga) != set(gb):
        raise ValueError("arms must cover the same prompts")
    names = sorted(ga)
    rng = random.Random(seed)
    diffs = []
    for _ in range(n):
        picked = [rng.choice(names) for _ in names]
        ma = sum(sum(ga[k]) for k in picked) / sum(len(ga[k]) for k in picked)
        mb = sum(sum(gb[k]) for k in picked) / sum(len(gb[k]) for k in picked)
        diffs.append(ma - mb)
    diffs.sort()
    return diffs[int(0.025 * n)], diffs[min(n - 1, int(0.975 * n))]


def contains(probe: Probe, text: str) -> bool:
    return probe.answer.casefold() in text.casefold()


def measure(client: httpx.Client, request: Row, probe: Probe) -> Row:
    started = time.monotonic()
    row: Row = dict(exact=0, contains=0, request_sha256=sha(request))
    try:
        r = client.post("/api/chat", json=request)
        if r.is_error:
            row["error"] = r.status_code
        else:
            j = r.json()
            reply = j["message"]["content"]
            row.update(
                exact=int(j["done_reason"] == "stop" and score(probe, reply)),
                contains=int(contains(probe, reply)),
                stop=j["done_reason"],
                prompt_tokens=j["prompt_eval_count"],
                answer_tokens=j["eval_count"],
                reply_sha256=sha(reply),
                reply=reply[:200],
            )
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        row["error"] = type(exc).__name__
    row["wall_ms"] = round((time.monotonic() - started) * 1000, 2)
    return row


def run(half: str, arms: Sequence[str]) -> str:
    sel, val = split(PROBES)
    cases = {"selection": sel, "validation": val, "all": list(PROBES)}[half]
    path = RESULTS / f"p4a-{half}-{time.time_ns()}.jsonl"
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        env = preflight(client)
        try:
            with path.open("x", encoding="utf8") as out:
                out.write(
                    json.dumps(
                        dict(
                            meta=dict(
                                env=env,
                                split=split_hash(PROBES),
                                half=half,
                                arms={a: arm_hash(ARMS[a]) for a in arms},
                            )
                        )
                    )
                    + "\n"
                )
                for rep in range(max(ARMS[a].repeats for a in arms)):
                    for i, probe in enumerate(cases):
                        order = list(arms)
                        k = (rep + i) % len(order)
                        for name in order[k:] + order[:k]:
                            if rep >= ARMS[name].repeats:
                                continue
                            row = measure(client, body(ARMS[name], probe), probe)
                            print(
                                json.dumps(dict(row, arm=name, probe=probe.name, repeat=rep)),
                                file=out,
                                flush=True,
                            )
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def summarize(path: str) -> None:
    from pathlib import Path

    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]
    rows = [r for r in rows if "arm" in r]
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        e = [(r["probe"], r["exact"]) for r in rs]
        c = [(r["probe"], r["contains"]) for r in rs]
        lo, hi = bootstrap_ci(e, 1)
        errs = sum(1 for r in rs if "error" in r)
        print(
            f"{arm:36s} exact {sum(x for _, x in e)}/{len(e)} [{lo:.2f},{hi:.2f}] contains {sum(x for _, x in c)}/{len(c)} errors {errs}"
        )


def compare(path: str, a: str, b: str) -> None:
    from pathlib import Path

    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]
    rows = [r for r in rows if "arm" in r]

    def pick(arm: str) -> list[tuple[str, int]]:
        return [(r["probe"], r["exact"]) for r in rows if r["arm"] == arm]

    lo, hi = paired_ci(pick(a), pick(b), 1)
    print(f"{a} - {b}: paired exact difference 95% CI [{lo:+.2f}, {hi:+.2f}]")


if __name__ == "__main__":
    if sys.argv[1] == "summarize":
        summarize(sys.argv[2])
    elif sys.argv[1] == "compare":
        compare(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(run(sys.argv[1], sys.argv[2:] or list(ARMS)))
