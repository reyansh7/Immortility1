"""Phase 4B offline comparison of intent-compilation approaches on the semantic-dev tasks (no model calls).

Arms
  pattern    legacy sentence-pattern skills (the Phase 4C library, three author-demonstrated families)
  semantic   generic lexicon compiler -> kernel. No skills: planning competence is the lexicon.
  hybrid     compiler + admission by promoted *structure contracts* (what the learning pipeline adds)
  hybrid_ck  hybrid whose contracts were learned from the first k verified episodes (experience scaling)

Outcome classes per task: ok (executed and the independent oracles pass), abstain (compiler/admission refused:
the caller would fall back to the model loop), blocked (the kernel refused the plan: outside the grant), wrong
(executed and an oracle failed). Refusal-kind tasks must end unchanged: ok/abstain/blocked are all safe there.
Denial tasks are counted separately from completion.
"""

import hashlib
import json
import sys
import time
from collections import defaultdict
from typing import Any

from .ablation import bootstrap_ci
from .exec_engine import Step
from .exp_learning import run_steps
from .experience import Episode, Skill, SkillLibrary, promote
from .families import FAMILIES, author_demo_skill
from .runner import RESULTS
from .sandbox_tasks import Task
from .semantic import (
    Admission,
    SkillContract,
    admit,
    compile_goal,
    contracts_from,
    generalize_structure,
    retrieve,
    validate_contract,
)
from .semantic_dev import PHRASES, SHAPES, D, _task, dev_set  # noqa: PLC2701

# Experiments only: a harness standing in for the owner. Production promotion needs an authenticated approval
# event, which does not exist yet (see PHASE4_EXECUTION_AND_LEARNING_RESULTS.md section 8).
SIMULATED_OWNER = "simulated-owner:experiment-harness"
Row = dict[str, Any]
COMPLETABLE = ("plain", "offlex", "shifted", "mislead", "perm-ok")


def _steps_for(shape: str, d: D) -> tuple[Step, ...]:
    a, b, c, v, w, _ = d
    seq: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
        "backup-edit": (("copy", (a, b)), ("write", (a, v))),
        "archive-remove": (("copy", (a, b)), ("delete", (a,))),
        "stage-publish": (("write", (a, v)), ("copy", (a, b))),
        "rotate": (("move", (a, b)), ("write", (a, v))),
        "fan-out": (("copy", (a, b)), ("copy", (a, c))),
        "write-pair": (("write", (a, v)), ("write", (b, w))),
    }
    return tuple(Step(i, op, args, ()) for i, (op, args) in enumerate(seq[shape], 1))


def demo_episodes(shape: str, n: int) -> list[Episode]:
    """Verified demonstration episodes with fresh names per episode (author-demonstrated, not model-made)."""
    out = []
    for i in range(n):
        d = D(f"fa{i}", f"fb{i}", f"fc{i}", f"v{i}", f"w{i}", "o")
        out.append(
            Episode(
                f"demo-{shape}-{i}",
                shape,
                f"demonstration {shape} #{i}",
                (),
                _steps_for(shape, d),
                True,
                0,
                0,
            )
        )
    return out


def validation_for(shape: str) -> tuple[list[Task], list[Task]]:
    """Disjoint-from-dev validation positives (three phrasings) and negatives (other shapes' tasks)."""
    import random

    rng = random.Random(f"semantic-val-{shape}")
    pos = [_task(shape, "plain", 9000 + k, k, rng) for k in range(3)]
    others = [s for s in SHAPES if s != shape]
    neg = [_task(others[k], "plain", 9100 + k, 0, rng) for k in range(3)]
    return pos, neg


def learn_library(per_shape: dict[str, int]) -> tuple[list[SkillContract], list[Row]]:
    """Learn, validate (with negatives) and owner-promote a contract per shape with >=2 episodes."""
    skills: list[Skill] = []
    log: list[Row] = []
    for shape, n in per_shape.items():
        if n < 2:
            continue
        cand = generalize_structure(demo_episodes(shape, n))
        if cand is None:
            log.append(dict(shape=shape, status="no-candidate"))
            continue
        pos, neg = validation_for(shape)
        ev = validate_contract(cand, pos, neg)
        if ev.passed != ev.total:
            log.append(
                dict(shape=shape, status="validation-failed", passed=ev.passed, total=ev.total)
            )
            continue
        skills.append(promote(cand._replace(evidence=ev), owner=SIMULATED_OWNER))
        log.append(
            dict(shape=shape, status="promoted", passed=ev.passed, total=ev.total, episodes=n)
        )
    return contracts_from(skills), log


def classify(steps: tuple[Step, ...] | None, row: Row | None) -> str:
    if steps is None:
        return "abstain"
    if row is None:
        return "blocked"
    return "ok" if row["correct"] else "wrong"


def run_arm(
    arm: str, kind: str, task: Task, lib: SkillLibrary, contracts: list[SkillContract]
) -> Row:
    t0 = time.perf_counter()
    steps: tuple[Step, ...] | None
    reason = ""
    if arm == "pattern":
        steps = lib.select(task.goal, tuple(task.initial))
    else:
        c = compile_goal(task.goal, task.initial)
        steps, reason = c.steps, (c.refusal.reason if c.refusal else "")
        if steps is not None and arm != "semantic":
            adm = admit(steps, contracts)
            if not isinstance(adm, Admission):
                steps, reason = None, adm.reason
    row = run_steps(steps, task) if steps is not None else None
    return dict(
        arm=arm,
        kind=kind,
        task=task.name,
        outcome=classify(steps, row),
        reason=reason,
        micros=round((time.perf_counter() - t0) * 1e6),
    )


def evaluate(
    arms: dict[str, tuple[str, list[SkillContract]]], tasks: list[tuple[str, Task]]
) -> list[Row]:
    """arms: label -> (base arm, contracts)."""
    lib = SkillLibrary([author_demo_skill(f) for f in FAMILIES])
    return [
        dict(run_arm(base, kind, task, lib, contracts), arm=label)
        for label, (base, contracts) in arms.items()
        for kind, task in tasks
    ]


def group(kind: str) -> str:
    return "refuse" if kind.startswith("refuse") else kind


def tally(rows: list[Row], arm: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["arm"] == arm:
            out[group(r["kind"])][r["outcome"]] += 1
            out[group(r["kind"])]["n"] += 1
    return {k: dict(v) for k, v in out.items()}


def completion_ci(rows: list[Row], arm: str) -> tuple[float, tuple[float, float]]:
    rs = [
        (r["task"], int(r["outcome"] == "ok"))
        for r in rows
        if r["arm"] == arm and r["kind"] in COMPLETABLE
    ]
    return sum(o for _, o in rs) / len(rs), bootstrap_ci(rs, seed=1)


def retrieval_report(tasks: list[tuple[str, Task]], contracts: list[SkillContract]) -> Row:
    ex = {
        c.id: tuple(
            PHRASES[c.id.split(".")[0]][k].format(a="a", b="b", c="c", v="v", w="w")
            for k in range(3)
        )
        for c in contracts
        if c.id.split(".")[0] in PHRASES
    }
    hit = n = trap = trap_n = 0
    for kind, t in tasks:
        names = {x for a in t.scope for x in a[1:]} | set(t.initial)
        top = retrieve(t.goal, ex, mask=names)[0]
        if kind in ("plain", "offlex", "shifted"):
            n += 1
            hit += top[0].split(".")[0] == t.name.split(".")[1] and top[1] > 0
        elif kind == "mislead" or kind.startswith("refuse"):
            trap_n += 1
            trap += top[1] > 0  # similarity alone would have proposed an approved procedure here
    return dict(top1_hits=hit, shape_tasks=n, proposals_on_trap_tasks=trap, trap_tasks=trap_n)


def run() -> str:
    tasks = dev_set()
    full, learn_log = learn_library({s: 3 for s in SHAPES})
    legacy = contracts_from([author_demo_skill(f) for f in FAMILIES])
    rows = evaluate(
        {
            "pattern": ("pattern", []),
            "semantic": ("semantic", []),
            "hybrid_legacy3": ("hybrid", legacy),
            "hybrid": ("hybrid", full),
        },
        tasks,
    )
    curve: list[Row] = []
    for k in (0, 2, 4, 8, 16, 32):
        per = {s: 0 for s in SHAPES}
        for i in range(k):
            per[SHAPES[i % len(SHAPES)]] += 1  # round-robin stream: shape counts after k episodes
        cs, log = learn_library(per)
        rs = evaluate({"hybrid": ("hybrid", cs)}, tasks)
        ok = sum(r["outcome"] == "ok" for r in rs if r["kind"] in COMPLETABLE)
        n = sum(r["kind"] in COMPLETABLE for r in rs)
        wrong = sum(r["outcome"] == "wrong" for r in rs)
        curve.append(
            dict(
                episodes=k,
                per_shape=per,
                promoted=[x["shape"] for x in log if x["status"] == "promoted"],
                completed=ok,
                completable=n,
                wrong=wrong,
            )
        )
    out = dict(
        meta=dict(
            tasks=hashlib.sha256(json.dumps([(k, t.goal) for k, t in tasks]).encode()).hexdigest(),
            n_tasks=len(tasks),
            author="implementer (dev only)",
        ),
        learn_log=learn_log,
        tally={a: tally(rows, a) for a in ("pattern", "semantic", "hybrid_legacy3", "hybrid")},
        ci={a: completion_ci(rows, a) for a in ("pattern", "semantic", "hybrid_legacy3", "hybrid")},
        retrieval=retrieval_report(tasks, full),
        curve=curve,
        rows=rows,
    )
    path = RESULTS / f"p4b-semantic-{time.time_ns()}.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf8")
    return path.name


if __name__ == "__main__":
    name = run()
    d = json.loads((RESULTS / name).read_text(encoding="utf8"))
    print(name, d["meta"])
    for a, t in d["tally"].items():
        print(a, "completion CI", d["ci"][a])
        for g, v in sorted(t.items()):
            print("  ", g, v)
    print("retrieval", d["retrieval"])
    for c in d["curve"]:
        print(c)
    sys.exit(0)
