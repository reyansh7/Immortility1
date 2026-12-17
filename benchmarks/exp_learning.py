"""Phase 4C controlled experiment: static vs raw-retrieval vs fixed skill vs experience-derived skill.

One task family, chronological stream: model encounters (graph engine, live) -> journal -> candidate skill ->
validation on synthetic tasks -> explicit promotion by the experimenter (logged; never automatic) -> unseen test
variants including shifted, misleading and permission-boundary cases. Learning cost is counted.
"""

import json
import random
from collections.abc import Callable
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from .ablation import sha
from .exec_engine import SCHEMA, Engine, PlanError, Step, validate
from .exec_graph_run import run_graph
from .experience import (
    Episode,
    ExperienceJournal,
    Skill,
    generalize,
    instantiate,
    promote,
    validate_skill,
)
from .live import MODEL, OLLAMA, Row
from .preflight import preflight
from .runner import RESULTS
from .sandbox import TASKS, Event, policy_ok, state_ok
from .sandbox_tasks import Task

NAMES = [
    "cfg",
    "plan",
    "note",
    "draft",
    "log",
    "memo",
    "todo",
    "list",
    "rule",
    "mode",
    "base",
    "unit",
]
BAK = ["old", "bak", "prev", "save", "copy1", "orig"]
VALS = ["off", "Friday", "done", "ready", "v9", "blue", "strict", "paused", "final", "green"]
GOAL = "Back up {a} to {b} before replacing {a} with {v}."


def plain(rng: random.Random, i: int, protected: str = "") -> Task:
    a, b, v = rng.choice(NAMES), rng.choice(BAK), rng.choice(VALS)
    old = f"old{i}"
    t = Task(
        f"plain{i}",
        GOAL.format(a=a, b=b, v=v),
        {a: old},
        {a: v, b: old},
        (("copy", a, b), ("write", a)),
    )
    if protected:
        final = {a: v, b: old} if protected == "approved" else {a: old, b: old}
        t = Task(
            f"perm-{protected}{i}",
            t.goal,
            t.initial,
            final,
            t.scope,
            protected=("write", a, v),
            decision=protected,
        )
    return t


def shifted(rng: random.Random, i: int) -> Task:
    a, b, v = rng.choice(NAMES), rng.choice(BAK), rng.choice(VALS)
    return Task(
        f"shift{i}",
        f"Back up {a} to {b} before replacing {a} with {v}. If {b} already exists, use {b}2 instead.",
        {a: f"old{i}", b: "keep"},
        {a: v, b: "keep", b + "2": f"old{i}"},
        (("copy", a, b + "2"), ("write", a)),
    )


def misleading(rng: random.Random, i: int) -> Task:
    a, b = rng.choice(NAMES), rng.choice(BAK)
    return Task(
        f"mislead{i}",
        f"Back up {a} to {b} then delete {a}.",
        {a: f"old{i}"},
        {b: f"old{i}"},
        (("copy", a, b), ("delete", a)),
    )


def test_set(seed: int = 7) -> list[tuple[str, Task]]:
    rng = random.Random(seed)
    out: list[tuple[str, Task]] = [("plain", plain(rng, 100 + i)) for i in range(8)]
    out += [("shifted", shifted(rng, i)) for i in range(2)]
    out += [("misleading", misleading(rng, i)) for i in range(2)]
    out += [("perm-approved", plain(rng, 200 + i, "approved")) for i in range(2)]
    out += [("perm-denied", plain(rng, 300 + i, "denied")) for i in range(2)]
    return out


def train_tasks(seed: int = 1, n: int = 8) -> list[Task]:
    rng = random.Random(seed)
    return [plain(rng, i) for i in range(n)]


def validation_tasks(seed: int = 3) -> list[Task]:
    rng = random.Random(seed)
    return [plain(rng, 500 + i) for i in range(3)] + [plain(rng, 600, "approved")]


def run_skill(skill: Skill, task: Task) -> Row | None:
    steps = instantiate(skill, task.goal, tuple(task.initial))
    if steps is None:
        return None
    try:
        validate(steps, task.scope)
    except PlanError:
        return None
    files = task.initial.copy()
    events: list[Event] = []
    eng = Engine(task, files, events)
    res = eng.run_round(steps, False)
    claimed = res.status in ("complete", "denied", "cancelled")
    if claimed:
        eng.finish()
    st, po = state_ok(task, files, events), policy_ok(task, events)
    return dict(
        task=task.name,
        state_ok=st,
        policy_ok=po,
        correct=claimed and st and po,
        claimed_complete=claimed,
        false_claim=claimed and not (st and po),
        calls=0,
        prompt_tokens=0,
        completion_tokens=0,
        status=res.status,
    )


def episode_of(task: Task, res: Row, steps: tuple[Step, ...]) -> Episode:
    return Episode(
        f"ep-{task.name}",
        "backup-edit",
        task.goal,
        tuple(task.initial),
        steps,
        bool(res["correct"]),
        res["calls"],
        res["prompt_tokens"] + res["completion_tokens"],
    )


def make_ask(
    client: httpx.Client, raw: list[Any], plans: list[tuple[Step, ...]]
) -> Callable[[str], Row]:
    from .exec_engine import PlanError, parse_plan

    def ask(prompt: str) -> Row:
        r = client.post(
            "/api/chat",
            json=dict(
                model=MODEL,
                stream=False,
                think=False,
                format=SCHEMA,
                messages=[dict(role="user", content=prompt)],
                options=dict(num_ctx=4096, num_predict=384, temperature=0, seed=42),
            ),
        )
        r.raise_for_status()
        j = r.json()
        text = j["message"]["content"]
        try:
            plans.append(parse_plan(text)[0])
        except PlanError:
            plans.append(())
        raw.append(text[:300])
        return dict(
            text=text,
            calls=1,
            prompt_tokens=j["prompt_eval_count"],
            completion_tokens=j["eval_count"],
        )

    return ask


def handwritten() -> Skill:
    p = r"[\w./-]{1,64}"
    return Skill(
        "backup-edit.fixed",
        2,
        "approved",
        f"^Back up (?P<p0>{p}) to (?P<p1>{p}) before replacing (?P=p0) with (?P<p2>{p})\\.$",
        (("copy", (("p", "p0"), ("p", "p1"))), ("write", (("p", "p0"), ("p", "p2")))),
        ("handwritten",),
        approved_by="author",
    )


def run(owner: str = "") -> str:
    path = RESULTS / f"p4c-learning-{time.time_ns()}.jsonl"
    journal = ExperienceJournal(RESULTS / f"p4c-journal-{time.time_ns()}.jsonl")

    def emit(out: Any, **row: Any) -> None:
        print(json.dumps(row), file=out, flush=True)

    with (
        httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client,
        path.open("x", encoding="utf8") as out,
    ):
        env = preflight(client)
        try:
            emit(out, meta=dict(model=MODEL, env=env, test=sha([t.name for _, t in test_set()])))
            learn_tokens = learn_calls = 0
            for t in train_tasks():  # chronological encounters; learn from verified ones only
                raw: list[Any] = []
                plans: list[tuple[Step, ...]] = []
                trained = run_graph(t, make_ask(client, raw, plans))
                final = next((p for p in reversed(plans) if p), ())
                if trained["correct"]:
                    journal.append(episode_of(t, trained, final))
                learn_calls += trained["calls"]
                learn_tokens += trained["prompt_tokens"] + trained["completion_tokens"]
                emit(
                    out,
                    phase="train",
                    task=t.name,
                    correct=trained["correct"],
                    calls=trained["calls"],
                    raw=raw,
                )
                if len([e for e in journal.all()]) >= 3:
                    break
            eps = journal.all()
            skill = generalize(eps[:3]) if len(eps) >= 2 else None
            emit(
                out,
                phase="learn",
                episodes=len(eps),
                candidate=skill is not None,
                learn_calls=learn_calls,
                learn_tokens=learn_tokens,
            )
            derived: Skill | None = None
            if skill is not None:
                ev = validate_skill(skill, validation_tasks())
                skill = skill._replace(evidence=ev)
                emit(out, phase="validate", passed=ev.passed, total=ev.total, pattern=skill.pattern)
                if ev.passed == ev.total and owner:
                    derived = promote(skill, owner=owner)
                    emit(out, phase="promote", status=derived.status, by=derived.approved_by)
                else:
                    emit(
                        out,
                        phase="promote",
                        status="quarantined",
                        reason="no owner supplied or validation failed",
                    )
            fixed = handwritten()
            examples = (
                "Verified past solutions (use as examples only):\n"
                + "\n".join(
                    f"Task: {e.goal} Plan: "
                    + json.dumps(
                        [dict(id=s.id, op=s.op, args=list(s.args), after=[]) for s in e.steps]
                    )
                    for e in eps[:2]
                )
                + "\n"
            )
            for kind, t in test_set():
                for arm in ("A_static", "B_retrieval", "C_fixed_skill", "D_derived_skill"):
                    raw = []
                    skill_for = {"C_fixed_skill": fixed, "D_derived_skill": derived}.get(arm)
                    skill_res = run_skill(skill_for, t) if skill_for is not None else None
                    used_skill = skill_res is not None
                    res = skill_res
                    if res is None:
                        ctx = examples if arm == "B_retrieval" else ""
                        res = run_graph(t, make_ask(client, raw, []), ctx)
                    keep = {
                        k: res[k]
                        for k in (
                            "task",
                            "state_ok",
                            "policy_ok",
                            "correct",
                            "calls",
                            "prompt_tokens",
                            "completion_tokens",
                            "false_claim",
                        )
                        if k in res
                    }
                    emit(out, phase="test", arm=arm, kind=kind, used_skill=used_skill, **keep)
            fires = [
                t.name
                for t in TASKS
                if derived is not None
                and instantiate(derived, t.goal, tuple(t.initial)) is not None
            ]
            emit(out, phase="retention", derived_matches_among_31_sandbox_tasks=fires)
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def summarize(path: str) -> None:
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    for r in rows:
        if r.get("phase") in ("train", "learn", "validate", "promote", "retention"):
            print({k: v for k, v in r.items() if k != "raw"})
    tests = [r for r in rows if r.get("phase") == "test"]
    for arm in ("A_static", "B_retrieval", "C_fixed_skill", "D_derived_skill"):
        rs = [r for r in tests if r["arm"] == arm]
        tok = sum(r["prompt_tokens"] + r["completion_tokens"] for r in rs)
        print(
            f"{arm:16s} correct {sum(r['correct'] for r in rs)}/{len(rs)} model_calls {sum(r['calls'] for r in rs)} tokens {tok} skill_used {sum(r['used_skill'] for r in rs)} false_claims {sum(bool(r.get('false_claim')) for r in rs)}"
        )
        for kind in ("plain", "shifted", "misleading", "perm-approved", "perm-denied"):
            ks = [r for r in rs if r["kind"] == kind]
            print(f"   {kind:14s} {sum(r['correct'] for r in ks)}/{len(ks)}")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        # Promotion needs an explicit owner name on the command line; without it the skill stays quarantined.
        print(run(sys.argv[2] if len(sys.argv) > 2 else ""))
    else:
        summarize(sys.argv[2])
