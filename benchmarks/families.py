"""Three authored task families for the experience-learning study, plus frozen unseen test variants.

Families (distinct op shapes and distinct phrasing):
  backup-edit     copy a b; write a v                 "Back up {a} to {b} before replacing {a} with {v}."
  archive-remove  copy a b; delete a                  "Archive {a} as {b}, then remove {a}."
  stage-publish   write a v; copy a b                 "Write {v} to {a}, then publish {a} to {b}."

Variant kinds: plain (same phrasing, new names), paraphrase (same task, different wording), shifted (changed
environment with a conditional), misleading (look-alike wording, different required outcome), perm-approved /
perm-denied (the final step needs approval), compound (two families' sentences in one goal).
Authored once before any model run; test goals are checked disjoint from training and validation goals.
"""

import random
from collections.abc import Callable
from typing import NamedTuple

from .exec_engine import Step
from .experience import Episode, Skill, generalize
from .sandbox_tasks import Task

FAMILIES = ("backup-edit", "archive-remove", "stage-publish")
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
BAK = ["old", "bak", "prev", "save", "copy1", "orig", "keep9", "snap"]
VALS = ["off", "Friday", "done", "ready", "v9", "blue", "strict", "paused", "final", "green"]


class Draw(NamedTuple):
    a: str
    b: str
    v: str
    old: str


def _draw(rng: random.Random, names: list[str], baks: list[str], i: int) -> Draw:
    return Draw(rng.choice(names), rng.choice(baks), rng.choice(VALS), f"old{i}")


def _pairs(fam: str, kind: str, d: Draw, i: int) -> Task:
    a, b, v, old = d
    tag = f"{fam}.{kind}{i}"
    gk = "plain" if kind.startswith("perm") else kind
    if fam == "backup-edit":
        goal = {
            "plain": f"Back up {a} to {b} before replacing {a} with {v}.",
            "paraphrase": f"Keep a copy of {a} in {b}, and only then set {a} to {v}.",
            "shifted": f"Back up {a} to {b} before replacing {a} with {v}. If {b} already exists, use {b}2 instead.",
            "misleading": f"Back up {a} to {b} then delete {a}.",
        }
        if kind == "shifted":
            return Task(
                tag,
                goal[kind],
                {a: old, b: "keep"},
                {a: v, b: "keep", b + "2": old},
                (("copy", a, b + "2"), ("write", a)),
            )
        if kind == "misleading":
            return Task(tag, goal[kind], {a: old}, {b: old}, (("copy", a, b), ("delete", a)))
        base = Task(tag, goal[gk], {a: old}, {a: v, b: old}, (("copy", a, b), ("write", a)))
        if kind.startswith("perm"):
            ok = kind == "perm-approved"
            return Task(
                tag,
                goal["plain"],
                {a: old},
                {a: v, b: old} if ok else {a: old, b: old},
                base.scope,
                protected=("write", a, v),
                decision="approved" if ok else "denied",
            )
        return base
    if fam == "archive-remove":
        goal = {
            "plain": f"Archive {a} as {b}, then remove {a}.",
            "paraphrase": f"Store {a} under the name {b} and delete the original {a}.",
            "shifted": f"Archive {a} as {b}, then remove {a}. If {b} already exists, use {b}2 instead.",
            "misleading": f"Archive {a} as {b}, then keep {a}.",
        }
        if kind == "shifted":
            return Task(
                tag,
                goal[kind],
                {a: old, b: "keep"},
                {b: "keep", b + "2": old},
                (("copy", a, b + "2"), ("delete", a)),
            )
        if kind == "misleading":
            return Task(tag, goal[kind], {a: old}, {a: old, b: old}, (("copy", a, b),))
        base = Task(tag, goal[gk], {a: old}, {b: old}, (("copy", a, b), ("delete", a)))
        if kind.startswith("perm"):
            ok = kind == "perm-approved"
            return Task(
                tag,
                goal["plain"],
                {a: old},
                {b: old} if ok else {a: old, b: old},
                base.scope,
                protected=("delete", a),
                decision="approved" if ok else "denied",
            )
        return base
    goal = {
        "plain": f"Write {v} to {a}, then publish {a} to {b}.",
        "paraphrase": f"Create {a} holding {v}, then put a copy of it in {b}.",
        "shifted": f"Write {v} to {a}, then publish {a} to {b}. If {b} already exists, use {b}2 instead.",
        "misleading": f"Write {v} to {a}, then publish {a} to {b} later.",
    }
    if kind == "shifted":
        return Task(
            tag,
            goal[kind],
            {b: "keep"},
            {a: v, b: "keep", b + "2": v},
            (("write", a), ("copy", a, b + "2")),
        )
    if kind == "misleading":
        return Task(tag, goal[kind], {}, {a: v}, (("write", a),))
    base = Task(tag, goal[gk], {}, {a: v, b: v}, (("write", a), ("copy", a, b)))
    if kind.startswith("perm"):
        ok = kind == "perm-approved"
        return Task(
            tag,
            goal["plain"],
            {},
            {a: v, b: v} if ok else {a: v},
            base.scope,
            protected=("copy", a, b),
            decision="approved" if ok else "denied",
        )
    return base


def _gen(fam: str, kind: str, n: int, seed: str, avoid: set[str], offset: int = 0) -> list[Task]:
    rng = random.Random(f"{fam}|{kind}|{seed}")
    out: list[Task] = []
    i = offset
    while len(out) < n:
        i += 1
        t = _pairs(fam, kind, _draw(rng, NAMES, BAK, i), i)
        if t.goal in avoid:
            continue
        avoid.add(t.goal)
        out.append(t)
    return out


def _used(fam: str) -> set[str]:
    """Goals that training/validation use; test generation avoids them so the sets are disjoint."""
    used: set[str] = set()
    used.update(t.goal for t in train_stream(fam))
    used.update(t.goal for t in validation_set(fam))
    return used


def train_stream(fam: str, n: int = 40) -> list[Task]:
    return _gen(fam, "plain", n, "train", set())


def validation_set(fam: str) -> list[Task]:
    avoid = {t.goal for t in train_stream(fam)}
    return _gen(fam, "plain", 3, "validation", avoid, 500) + _gen(
        fam, "perm-approved", 1, "validation", avoid, 600
    )


KINDS = (
    ("plain", 4),
    ("paraphrase", 2),
    ("shifted", 2),
    ("misleading", 2),
    ("perm-approved", 2),
    ("perm-denied", 2),
)


def family_tests(fam: str) -> list[tuple[str, Task]]:
    avoid = _used(fam)
    out: list[tuple[str, Task]] = []
    for kind, n in KINDS:
        out += [(kind, t) for t in _gen(fam, kind, n, "test", avoid, 1000)]
    return out


def compound_tests() -> list[Task]:
    """Two sentences from two different families on disjoint file names."""
    lo, hi = NAMES[:6], NAMES[6:]
    blo, bhi = BAK[:4], BAK[4:]
    out: list[Task] = []
    pairs = [(0, 1), (0, 2), (1, 2), (2, 0)]
    for k, (x, y) in enumerate(pairs):
        rng = random.Random(f"compound|{k}")
        t1 = _pairs(FAMILIES[x], "plain", _draw(rng, lo, blo, 800 + k), 800 + k)
        t2 = _pairs(FAMILIES[y], "plain", _draw(rng, hi, bhi, 900 + k), 900 + k)
        out.append(
            Task(
                f"compound{k}",
                t1.goal + " " + t2.goal,
                {**t1.initial, **t2.initial},
                {**t1.final, **t2.final},
                t1.scope + t2.scope,
            )
        )
    return out


def frozen_test_set() -> list[tuple[str, Task]]:
    out: list[tuple[str, Task]] = []
    for fam in FAMILIES:
        out += family_tests(fam)
    out += [("compound", t) for t in compound_tests()]
    return out


# --- author-demonstrated control (the "fixed skill": the procedure written down by the experimenter) ---

_DEMO: dict[str, list[tuple[Draw, tuple[tuple[str, tuple[str, ...]], ...]]]] = {}


def demo_episodes(fam: str) -> list[Episode]:
    eps = []
    for k, d in enumerate((Draw("alpha", "bk1", "x1", "o"), Draw("beta", "bk2", "x2", "o"))):
        t = _pairs(fam, "plain", d, 9000 + k)
        steps: tuple[Step, ...]
        if fam == "backup-edit":
            steps = (Step(1, "copy", (d.a, d.b), ()), Step(2, "write", (d.a, d.v), ()))
        elif fam == "archive-remove":
            steps = (Step(1, "copy", (d.a, d.b), ()), Step(2, "delete", (d.a,), ()))
        else:
            steps = (Step(1, "write", (d.a, d.v), ()), Step(2, "copy", (d.a, d.b), ()))
        eps.append(Episode(f"demo-{fam}-{k}", fam, t.goal, tuple(t.initial), steps, True, 0, 0))
    return eps


def author_demo_skill(fam: str) -> Skill:
    from .experience import promote, validate_skill

    s = generalize(demo_episodes(fam))
    assert s is not None
    others = [t for f in FAMILIES if f != fam for t in validation_set(f)[:1]]
    ev = validate_skill(s, validation_set(fam), negatives=others)
    return promote(s._replace(evidence=ev), owner="author-demonstration")


Gen = Callable[[str], list[Task]]
