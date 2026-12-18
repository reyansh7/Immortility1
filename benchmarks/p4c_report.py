"""Fail-closed analysis of Phase 4C public development captures.

No model access. Counterfactual replays charge only calls that a strategy would make.
"""

import argparse
import hashlib
import json
import random
import statistics
import time
from collections import Counter
from .sandbox import Event
from .exec_engine import Engine
from .p4c_recovery import failed, prospective
from dataclasses import asdict
from pathlib import Path

from .live import Row
from .p4c_live import OPTIONS, PINS, VERSION, sha
from .preflight import QUANT
from .p4c_study import (
    CHECKPOINTS,
    Experience,
    Plan,
    Rule,
    actions,
    apply_rule,
    compose,
    decode,
    feasible,
    induce,
    judge,
    rank,
    stream,
)

from .sandbox_tasks import TASKS, Task
from .semantic import compile_goal, model_ir, plan_ir
from .semantic_dev import SHAPES, _task, dev_set
from .sem_compare import COMPLETABLE

PILOT = {"direct", "ir", "fixed", "raw", "contrast", "constrained", "split"}
ARMS = {"direct", "ir", "raw", "static", "grounded"}


def orders(rows: list[Row]) -> Row:
    cells = {}
    complete = truncated = matches = 0
    for p in (False, True):
        for r in (False, True):
            part = [x for x in rows if (x["properties_first"], x["required_first"]) == (p, r)]
            requests = 0
            for row in part:
                for call in row["api"]:
                    try:
                        obj = json.loads(call["text"])
                    except ValueError:
                        truncated += 1
                        continue
                    expected = ["op", "file", "dst", "text"]
                    expected.insert(0 if p else 4, "request")
                    complete += 1
                    matches += int(list(obj) == expected)
                    requests += int(obj["request"])
            cells[f"P{int(p)}R{int(r)}"] = dict(
                success=sum(x["correct"] for x in part),
                requests=requests,
                calls=sum(len(x["api"]) for x in part),
            )
    table = {(x["task"], x["properties_first"], x["required_first"]): x for x in rows}
    disc = changed = 0
    for (task, p, r), x in table.items():
        if not r:
            other = table[task, p, True]
            disc += x["correct"] != other["correct"]
            changed += [c["text"] for c in x["api"]] != [c["text"] for c in other["api"]]
    first = {}
    for p in (True, False):
        first[str(p)] = sum(
            json.loads(x["api"][0]["text"])["request"]
            for x in rows
            if x["properties_first"] == p
            and not x["required_first"]
            and x["api"]
            and x["api"][0]["text"].strip().endswith("}")
        )
    return dict(
        first_requests=first,
        cells=cells,
        complete=complete,
        matches=matches,
        truncated=truncated,
        required_discordant=disc,
        required_text_changes=changed,
    )


def verify_study(rows: list[Row]) -> None:
    train = [r for r in rows if r["kind"] == "train"]
    seq = iter(train)
    n = 0
    for t in stream():
        for arm in ("first", "repair"):
            row = next(seq, None)
            if not row or (row["task"], row["arm"]) != (t.name, arm):
                raise ValueError("missing training attempt")
            if row["correct"]:
                n += 1
            if row["n"] != n:
                raise ValueError("checkpoint drift")
            if row["correct"]:
                break
        if n == 32:
            break
    if next(seq, None) or not n:
        raise ValueError("invalid training stream")
    expected = {
        (t.name, kind, a)
        for i, (kind, t) in enumerate(dev_set())
        for a in (ARMS | PILOT if i < 66 and i % 11 in (0, 6) else ARMS)
    }
    observed = [(x["task"], x["kind"], x["arm"]) for x in rows if x["kind"] != "train"]
    if len(observed) != len(expected) or set(observed) != expected:
        raise ValueError("incomplete or duplicate evaluation cases")


def usage_ok(r: Row) -> bool:
    if not r["api"]:
        return r.get("arm") == "ir" and r.get("reason") in (
            "negation",
            "goal-too-long",
            "too-many-names",
            "unsupported-intent",
        )
    return all(
        type(c.get(k)) is int and c[k] >= 0
        for c in r["api"]
        for k in ("prompt_tokens", "completion_tokens")
    )


def read_capture(path: Path, order: bool, typed: bool = False) -> tuple[Row, list[Row]]:
    data = path.read_bytes()
    header, *rows = [json.loads(line) for line in data.splitlines()]
    meta = header["meta"]
    if (
        meta["digest"] != PINS[meta["model"]]
        or meta["options"] != OPTIONS
        or meta["version"] != VERSION
        or meta["quant"] != QUANT
    ):
        raise ValueError("unmatched model or settings")
    if (typed or "collector_sha" in meta) and (not rows or "end" not in rows[-1]):
        raise ValueError("missing completion marker")
    if rows and "end" in rows[-1]:
        if rows.pop()["end"] != len(rows):
            raise ValueError("record count")
    if any("error_type" in r or not usage_ok(r) for r in rows):
        raise ValueError("incomplete trial")
    if order:
        cells = [(x["task"], x["properties_first"], x["required_first"]) for x in rows]
        expected = {(t.name, p, r) for t in TASKS for p in (False, True) for r in (False, True)}
        if len(cells) != len(expected) or set(cells) != expected:
            raise ValueError("incomplete factorial")
    elif not typed:
        verify_study(rows)
    warm = meta.pop("warm")
    return dict(
        meta,
        path=path.name,
        sha256=hashlib.sha256(data).hexdigest(),
        preflight_tps=round(warm["completion_tokens"] * 1e9 / warm["decode_ns"], 2),
        warmup=cost([dict(api=[warm], wall_ms=warm["ms"])]),
    ), rows


def cost(rows: list[Row]) -> Row:
    calls = [c for r in rows for c in r.get("api", [])]
    inp = sum(c["prompt_tokens"] for c in calls)
    out = sum(c["completion_tokens"] for c in calls)
    wall = [r.get("wall_ms", 0) for r in rows]
    return dict(
        calls=len(calls),
        prompt=inp,
        generated=out,
        tokens=inp + out,
        ms=round(sum(wall), 3),
        median_ms=round(statistics.median(wall), 3) if wall else None,
    )


def invalid(r: Row) -> bool:
    return bool(r["invalid"] or r.get("reason") == "unparseable-model-output")


def stats(rows: list[Row]) -> Row:
    positive = [x for x in rows if x["kind"] in COMPLETABLE]
    refuse = [x for x in rows if x["kind"].startswith("refuse")]
    ok = sum(x["correct"] for x in positive)
    paid = cost(rows)
    return dict(
        n=len(positive),
        success=ok,
        deny=sum(x["kind"] == "perm-no" and x["correct"] for x in rows),
        reject=sum(x["status"] == "abstain" and not invalid(x) for x in refuse),
        refusal_mutations=sum(bool(x.get("mutated")) for x in refuse),
        invalid=sum(map(invalid, rows)),
        invalid_candidates=sum(r.get("invalid_candidates", int(invalid(r))) for r in rows),
        policy_fail=sum(not x["policy_ok"] for x in rows),
        false_claim=sum(x["false_claim"] for x in rows),
        **paid,
        tokens_per_success=round(paid["tokens"] / ok, 2) if ok else None,
        ms_per_success=round(paid["ms"] / ok, 3) if ok else None,
    )


def compositions() -> list[Task]:
    rng = random.Random("p4c-composition")
    tasks = []
    for i, shape in enumerate(SHAPES):
        a = _task(shape, "probe", 20000 + i, 0, rng)
        for _ in range(100):
            b = _task(SHAPES[(i + 1) % 6], "probe", 21000 + i, 1, rng)
            if {v for act in a.scope for v in act[1:]}.isdisjoint(
                v for act in b.scope for v in act[1:]
            ):
                break
        else:
            raise ValueError("overlapping probe resources")
        tasks.append(
            Task(
                "compose" + str(i),
                a.goal + " " + b.goal,
                {**a.initial, **b.initial},
                {**a.final, **b.final},
                a.scope + b.scope,
            )
        )
    return tasks


def automatic(t: Task, kind: str, policy: str, memory: list[Experience], rules: list[Rule]) -> Row:
    start = time.perf_counter()
    plan: Plan | None = None
    if policy == "compiler":
        plan = compile_goal(t.goal, t.initial).steps
    elif policy == "literal" and memory:
        plan = rank(t, memory)[0][1]
    elif policy == "composed":
        plan = compose(t, rules)
    elif policy == "skill":
        plan = apply_rule(t, rules)
    result = judge(t, plan)
    if kind.startswith("refuse"):
        result["mutated"] = mutated(t, dict(plan=actions(plan or ())))
    return dict(
        result,
        task=t.name,
        kind=kind,
        arm=policy,
        plan=actions(plan or ()),
        wall_ms=(time.perf_counter() - start) * 1000,
    )


def replay(memory: list[Experience], rows: list[Row], history: list[Row]) -> tuple[Row, list[Row]]:
    start = time.perf_counter()
    rules = induce(memory)
    learn_ms = (time.perf_counter() - start) * 1000
    out: Row = dict(
        n=len(memory), rules=len(rules), learn_ms=round(learn_ms, 3), training=cost(history)
    )
    direct = {r["task"]: r for r in rows if r["arm"] == "direct"}
    dev = dev_set()
    skill = [automatic(t, k, "skill", memory, rules) for k, t in dev]
    literal = [automatic(t, k, "literal", memory, rules) for k, t in dev]
    for kind, t in dev:
        if kind.startswith("refuse"):
            row = direct[t.name]
            row["mutated"] = mutated(t, row)
    adaptive = [
        r
        if r["plan"]
        else dict(direct[r["task"]], wall_ms=r["wall_ms"] + direct[r["task"]]["wall_ms"])
        for r in skill
    ]
    for arm, records in [
        ("skill", skill),
        ("literal", literal),
        ("frozen", [direct[t.name] for _, t in dev]),
        ("adaptive", adaptive),
    ]:
        out[arm] = stats(records)
        out[arm]["by_shape"] = [
            sum(x["correct"] for x in records[i : i + 6]) for i in range(0, 66, 11)
        ]
        out[arm]["same"] = sum(x["correct"] for i, x in enumerate(records) if i < 66 and i % 11 < 4)
        out[arm]["held"] = sum(
            x["correct"] for i, x in enumerate(records) if i < 66 and i % 11 in (4, 5, 6)
        )
        if arm != "frozen":
            score = out[arm]["success"]
            out[arm]["total_tokens_per_success"] = (
                round((out["training"]["tokens"] + out[arm]["tokens"]) / score, 2)
                if score
                else None
            )
            out[arm]["total_ms"] = round(
                out["training"]["ms"] + out[arm]["ms"] + (0 if arm == "literal" else learn_ms), 3
            )
    out["rescued"] = [
        r["task"]
        for r in skill
        if r["kind"] in COMPLETABLE and r["correct"] and not direct[r["task"]]["correct"]
    ]
    out["lost"] = [
        r["task"]
        for r in skill
        if r["kind"] in COMPLETABLE
        and r["plan"]
        and not r["correct"]
        and direct[r["task"]]["correct"]
    ]
    out["training_replay"] = stats(
        [automatic(t, "plain", "skill", memory, rules) for t, _ in memory]
    )
    out["composed"] = stats(
        [automatic(t, "plain", "composed", memory, rules) for t in compositions()]
    )
    return out, skill


def experiences(train: list[Row]) -> list[Experience]:
    tasks = {t.name: t for t in stream()}
    accepted = []
    for r in train:
        if r["correct"]:
            t = tasks[r["task"]]
            steps = decode(json.dumps(r["plan"]))
            if not judge(t, steps)["correct"]:
                raise ValueError("unverified experience")
            accepted.append((t, steps))
    return accepted


def mutated(t: Task, r: Row) -> bool:
    if "trace" in r:
        return any(e["executed"] and e["action"][0] != "read" for e in r["trace"])
    steps = decode(json.dumps(r.get("plan", [])))
    if not steps:
        return False
    events: list[Event] = []
    Engine(t, t.initial.copy(), events).run_round(steps, False)
    return any(e.executed and e.action[0] != "read" for e in events)


def analyze(rows: list[Row]) -> Row:
    train = [x for x in rows if x["kind"] == "train"]
    dev = [x for x in rows if x["kind"] != "train"]
    memory = experiences(train)
    curve = []
    skill: list[Row] = []
    for n in sorted({n for n in CHECKPOINTS if n <= len(memory)} | {len(memory)}):
        end = 0 if n == 0 else next(i + 1 for i, r in enumerate(train) if r["n"] == n)
        point, skill = replay(memory[:n], dev, train[:end] if n != len(memory) else train)
        curve.append(point)
    fresh = experiences([r for r in train if r["arm"] == "first"])
    repaired = experiences([r for r in train if r["arm"] == "repair"])
    matched = min(len(fresh), len(repaired))
    origin = {}
    for label, subset in [
        ("only_recovery", repaired),
        ("only_first", fresh),
        ("first_matched", fresh[:matched]),
        ("recovery_matched", repaired[:matched]),
        ("mixed_matched", memory[:matched]),
    ]:
        point, _ = replay(subset, dev, train)
        origin[label] = {
            k: point[k] for k in ("n", "rules", "skill", "adaptive", "rescued", "lost")
        }
    tasks = {t.name: t for _, t in dev_set()}
    pilot = {r["task"] for r in dev if r["arm"] == "split"}
    compiler = [automatic(t, k, "compiler", [], []) for k, t in dev_set()]
    allrows = dev + compiler + skill
    for r in allrows:
        if r["kind"].startswith("refuse"):
            r["mutated"] = mutated(tasks[r["task"]], r)
    # Independent precondition screen. No task oracle, success flag or target state in selection.
    two = []
    for r in dev:
        if r["arm"] == "constrained":
            alt = next(x for x in dev if x["arm"] == "split" and x["task"] == r["task"])
            t = tasks[r["task"]]
            start = time.perf_counter()
            chosen = next((x for x in [r, alt] if feasible(t, decode(json.dumps(x["plan"])))), None)
            result = (
                judge(t, None) if chosen is None else judge(t, decode(json.dumps(chosen["plan"])))
            )
            two.append(
                dict(
                    result,
                    kind=r["kind"],
                    invalid_candidates=int(invalid(r)) + int(invalid(alt)),
                    api=r["api"] + alt["api"],
                    wall_ms=r["wall_ms"] + alt["wall_ms"] + (time.perf_counter() - start) * 1000,
                )
            )
    return dict(
        arms={
            arm: stats([r for r in allrows if r["arm"] == arm])
            for arm in sorted(ARMS | {"compiler", "skill"})
        },
        pilot={
            arm: stats([r for r in allrows if r["task"] in pilot and r["arm"] == arm])
            for arm in sorted(PILOT | {"compiler", "skill"})
        }
        | {"validated_pair": stats(two)},
        checkpoints=curve,
        origins=origin,
        train=cost(train),
        all_calls=cost(rows),
        causes={
            arm: dict(Counter(x["cause"] for x in train if x["arm"] == arm))
            for arm in ("first", "repair")
        },
        ir_reasons=dict(Counter(x.get("reason") or x["cause"] for x in dev if x["arm"] == "ir")),
        evidence=[dict(task=t.name, plan=actions(plan)) for t, plan in memory],
    )


def followup(rows: list[Row], extra: list[Row]) -> Row:
    train = [r for r in rows if r["kind"] == "train"]
    dev = [r for r in rows if r["kind"] != "train"]
    if [x["task"] for x in extra] != [t.name for t in failed(train)]:
        raise ValueError("typed trial order or coverage")
    latest = {x["task"]: x for x in extra}
    history = []
    for r in train:
        history.append(r)
        if r["arm"] == "repair" and r["task"] in latest:
            history.append(latest[r["task"]])
    memory = experiences(history)
    fixed = experiences(train)
    rescue = experiences(extra)
    matched = min(len(rescue), len(fixed))
    points = []
    for n in sorted({i for i in CHECKPOINTS if i <= len(memory)} | {len(memory)}):
        end = 0 if n == 0 else [i + 1 for i, r in enumerate(history) if r["correct"]][n - 1]
        point, _ = replay(memory[:n], dev, history[:end] if n != len(memory) else history)
        points.append(point)
    controls = {}
    for name, m in [
        ("fixed_memory", fixed),
        ("all_repairs", rescue),
        ("fixed_matched", fixed[:matched]),
        ("repairs_matched", rescue[:matched]),
        ("mixed_matched", memory[:matched]),
        ("combined", memory),
    ]:
        point, _ = replay(m, dev, history)
        rules = induce(m)
        future = [automatic(t, "plain", "skill", m, rules) for _, t in prospective()]
        controls[name] = dict(
            n=len(m),
            rules=len(rules),
            dev=point["skill"],
            adaptive=point["adaptive"],
            prospective=stats(future),
            by_phrase=[sum(x["correct"] for x in future[j::4]) for j in range(4)],
            rescued=point["rescued"],
            lost=point["lost"],
            composition=point["composed"],
        )
    return dict(
        checkpoints=points,
        controls=controls,
        causes=dict(Counter(x["cause"] for x in extra)),
        cost=cost(extra),
        learning=cost(history),
        evidence=[dict(task=t.name, plan=actions(plan)) for t, plan in memory],
    )


def replay_ir(rows: list[Row]) -> Row:
    tasks = {t.name: t for _, t in dev_set()}
    updated = []
    for r in rows:
        if r["arm"] != "ir":
            continue
        t = tasks[r["task"]]
        responses = iter(r["api"])
        c = plan_ir(model_ir(t.goal, t.initial, lambda *_: next(responses)), t.initial)
        if next(responses, None) is not None:
            raise ValueError("unconsumed inference")
        row = dict(
            judge(t, c.steps),
            kind=r["kind"],
            api=r["api"],
            reason=c.refusal.reason if c.refusal else "",
            plan=actions(c.steps or ()),
        )
        row["mutated"] = mutated(t, row)
        updated.append(row)
    return stats(updated)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("order", type=Path)
    parser.add_argument("study", type=Path)
    parser.add_argument("--typed", type=Path)
    args = parser.parse_args()
    om, order = read_capture(args.order, True)
    sm, study = read_capture(args.study, False)
    if om["model"] != sm["model"]:
        raise ValueError("model mismatch")
    start = time.perf_counter()
    result = dict(
        factorial_cost=cost(order),
        order_capture=om,
        study_capture=sm,
        dev_sha=sha([(k, asdict(t)) for k, t in dev_set()]),
        factorial=orders(order),
        **analyze(study),
    )
    result["ir_replay"] = replay_ir(study)
    if args.typed:
        fm, extra = read_capture(args.typed, False, True)
        if fm["model"] != sm["model"] or any(x["source"] != sm["sha256"] for x in extra):
            raise ValueError("unmatched recovery")
        result["typed_capture"] = fm
        result["r1"] = followup(study, extra)
    result["analysis_ms"] = round((time.perf_counter() - start) * 1000, 3)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
