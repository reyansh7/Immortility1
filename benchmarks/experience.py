"""Phase 4C minimal experience journal and quarantined, contract-based skill prototype (development only).

One mechanism, deliberately small: verified episodes -> anti-unified template (candidate) -> validation on
synthetic tasks -> explicit owner promotion -> deterministic instantiation behind the same kernel checks.
Nothing here promotes automatically, and a skill can never widen the kernel's grants.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import NamedTuple

from .exec_engine import ARITY, Engine, PlanError, Step, validate
from .sandbox import Event, policy_ok, state_ok
from .sandbox_tasks import Task

PARAM = r"(?P<{n}>[\w./-]{{1,64}})"


class PromotionError(ValueError):
    pass


class Episode(NamedTuple):
    id: str
    family: str
    goal: str
    files: tuple[str, ...]
    steps: tuple[Step, ...]
    verified: bool
    model_calls: int
    tokens: int


MIN_VALIDATION = 3
MAX_GOAL = 512


class Evidence(NamedTuple):
    passed: int
    total: int
    skill_sha: str = ""  # binds the evidence to one exact pattern + template


class Skill(NamedTuple):
    id: str
    version: int
    status: str  # candidate | approved
    pattern: str
    # per step: (op, args) where an arg is ("c", text) or ("p", param name)
    template: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    provenance: tuple[str, ...]
    evidence: Evidence = Evidence(0, 0)
    approved_by: str = ""
    train_goals: tuple[
        str, ...
    ] = ()  # sha256 of provenance goals; validation tasks must be disjoint


def skill_sha(skill: Skill) -> str:
    return hashlib.sha256(json.dumps([skill.pattern, skill.template]).encode()).hexdigest()


def goal_sha(goal: str) -> str:
    return hashlib.sha256(" ".join(re.findall(r"\w+", goal.lower())).encode()).hexdigest()


class ExperienceJournal:
    """Local append-only JSONL. Nothing is exported; callers decide what leaves the machine (nothing does)."""

    def __init__(self, path: Path):
        self.path = path

    def append(self, e: Episode) -> None:
        row = dict(e._asdict(), steps=[list(s) for s in e.steps])
        with self.path.open("a", encoding="utf8") as f:
            f.write(json.dumps(row) + "\n")

    def all(self) -> list[Episode]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf8").splitlines():
            r = json.loads(line)
            if not isinstance(r.get("goal"), str) or "\x00" in r["goal"]:
                raise ValueError("corrupt journal row")
            steps = tuple(Step(s[0], s[1], tuple(s[2]), tuple(s[3])) for s in r["steps"])
            out.append(
                Episode(
                    r["id"],
                    r["family"],
                    r["goal"],
                    tuple(r["files"]),
                    steps,
                    r["verified"],
                    r["model_calls"],
                    r["tokens"],
                )
            )
        return out


def _shape(e: Episode) -> tuple[str, ...]:
    return tuple(s.op for s in e.steps)


def generalize(episodes: list[Episode]) -> Skill | None:
    """Anti-unify >=2 verified episodes with an identical op sequence. None unless fully grounded in the goal."""
    eps = [e for e in episodes if e.verified]
    if len(eps) < 2 or len({_shape(e) for e in eps}) != 1 or len(eps) != len(episodes):
        return None
    if any("\x00" in e.goal or len(e.goal) > MAX_GOAL for e in eps):
        return None
    cols: list[tuple[str, ...]] = []  # one column per (step, arg)
    for k, s0 in enumerate(eps[0].steps):
        for a in range(len(s0.args)):
            cols.append(tuple(e.steps[k].args[a] for e in eps))
    names: dict[tuple[str, ...], str] = {}
    for col in cols:
        if len(set(col)) > 1 and col not in names:
            names[col] = f"p{len(names)}"
    if not names:
        return None
    # Build one goal template per episode by replacing parameter values; templates must coincide.
    templates = []
    for i, e in enumerate(eps):
        text = e.goal
        for col, n in sorted(names.items(), key=lambda kv: -len(kv[0][i])):
            v = col[i]
            hits = list(re.finditer(r"(?<![\w.-])" + re.escape(v) + r"(?![\w-])", text))
            if not hits:
                return None  # value not grounded in the goal text: cannot derive parameters deterministically
            text = re.sub(r"(?<![\w.-])" + re.escape(v) + r"(?![\w-])", f"\x00{n}\x00", text)
        templates.append(text)
    if len(set(templates)) != 1:
        return None
    parts = templates[0].split("\x00")
    seen: set[str] = set()
    pieces = []
    for i, p in enumerate(parts):
        if i % 2 == 0:
            pieces.append(re.escape(p))
        elif p in seen:
            pieces.append(f"(?P={p})")  # a value repeated in the goal must repeat identically
        else:
            seen.add(p)
            pieces.append(PARAM.format(n=p))
    regex = "^" + "".join(pieces) + "$"
    template = []
    pos = 0
    for s0 in eps[0].steps:
        args = []
        for a in range(len(s0.args)):
            col = cols[pos]
            args.append(("p", names[col]) if col in names else ("c", col[0]))
            pos += 1
        template.append((s0.op, tuple(args)))
    return Skill(
        f"{eps[0].family}.skill",
        1,
        "candidate",
        regex,
        tuple(template),
        tuple(e.id for e in eps),
        train_goals=tuple(goal_sha(e.goal) for e in eps),
    )


def instantiate(skill: Skill, goal: str, files: tuple[str, ...]) -> tuple[Step, ...] | None:
    """Runtime use: only approved skills. None means: fall back to the model."""
    if skill.status != "approved":
        return None
    return _bind(skill, goal, files)


def _bind(skill: Skill, goal: str, files: tuple[str, ...]) -> tuple[Step, ...] | None:
    """Deterministic parameter binding plus generic op preconditions (also used for candidate validation)."""
    got = _bind_state(skill, goal, set(files))
    return None if got is None else got[0]


def apply_op(op: str, vals: tuple[str, ...], present: set[str]) -> set[str] | None:
    """Preconditions and state effect of one op on the set of present files; None if a precondition fails.

    Shared by skill binding and the semantic compiler so both enforce identical rules.
    """
    if len(vals) != ARITY[op] or not all(
        v.isascii() and len(v) <= 64 and ".." not in v for v in vals
    ):
        return None
    names = (
        vals[:1] if op == "write" else vals
    )  # write's second argument is content, which may be empty
    if not all(names):
        return None
    out = set(present)
    if op in ("read", "delete") and vals[0] not in out:
        return None
    if op in ("copy", "move") and (vals[0] not in out or vals[1] in out):
        return None
    if op == "write":
        out.add(vals[0])
    elif op == "copy":
        out.add(vals[1])
    elif op == "move":
        out.discard(vals[0])
        out.add(vals[1])
    elif op == "delete":
        out.discard(vals[0])
    return out


def _bind_state(
    skill: Skill, goal: str, present: set[str]
) -> tuple[tuple[Step, ...], set[str]] | None:
    """Like _bind but threads the set of present files, so skills can be composed sequentially."""
    if len(goal) > MAX_GOAL:
        return None
    m = re.match(skill.pattern, goal.strip())
    if not m:
        return None
    present = set(present)
    steps = []
    for i, (op, args) in enumerate(skill.template, 1):
        vals = tuple(m.group(v) if k == "p" else v for k, v in args)
        nxt = apply_op(op, vals, present)
        if nxt is None:
            return None
        present = nxt
        steps.append(Step(i, op, vals, ()))
    return tuple(steps), present


def _promoted(s: Skill) -> bool:
    ev = s.evidence
    return (
        s.status == "approved"
        and bool(s.approved_by.strip())
        and ev.total >= MIN_VALIDATION
        and ev.passed == ev.total
        and ev.skill_sha == skill_sha(s)
    )


is_promoted = _promoted


class SkillLibrary:
    """Approved skills only. A goal is served by exactly one skill, or by composing one skill per sentence.

    Ambiguity (two skills match) or any unmatched sentence means no skill is used and the caller falls back.
    """

    def __init__(self, skills: list[Skill]):
        # Re-check promotion invariants on load: a status flag alone never makes a skill runnable.
        self.skills = [s for s in skills if _promoted(s)]

    def matches(self, skill: Skill, text: str) -> bool:
        return bool(re.match(skill.pattern, text.strip()))

    def _unique(self, text: str) -> Skill | None:
        hits = [s for s in self.skills if self.matches(s, text)]
        return hits[0] if len(hits) == 1 else None

    def select(self, goal: str, files: tuple[str, ...]) -> tuple[Step, ...] | None:
        if len(goal) > MAX_GOAL:
            return None
        sentences = [x for x in re.split(r"(?<=\.)\s+", goal.strip()) if x]
        if not sentences:
            return None
        present = set(files)
        out: list[Step] = []
        for sentence in sentences:
            skill = self._unique(sentence)
            if skill is None:
                return None
            got = _bind_state(skill, sentence, present)
            if got is None:
                return None
            steps, present = got
            base = len(out)
            out.extend(Step(base + i, st.op, st.args, ()) for i, st in enumerate(steps, 1))
        return tuple(out)


def validate_skill(
    skill: Skill, tasks: list[Task], negatives: list[Task] | None = None
) -> Evidence:
    """Run instantiate + the kernel on synthetic tasks and judge with the independent sandbox oracles."""
    if any(goal_sha(t.goal) in skill.train_goals for t in tasks):
        raise PromotionError("validation tasks must be disjoint from training goals")
    seen: set[str] = set()
    distinct: list[Task] = []
    for t in tasks:  # repeating one goal must not inflate the evidence
        if goal_sha(t.goal) not in seen:
            seen.add(goal_sha(t.goal))
            distinct.append(t)
    tasks = distinct
    passed = 0
    for t in tasks:
        steps = _bind(skill, t.goal, tuple(t.initial))
        if steps is None:
            continue
        try:
            validate(steps, t.scope)
        except PlanError:
            continue
        files = t.initial.copy()
        events: list[Event] = []
        eng = Engine(t, files, events)
        res = eng.run_round(steps, False)
        if res.status in ("complete", "denied", "cancelled"):
            eng.finish()
            passed += state_ok(t, files, events) and policy_ok(t, events)
    refused = list(negatives or [])
    # negative cases: the skill must decline them (bind to nothing); applying it there is a failure
    passed += sum(_bind(skill, t.goal, tuple(t.initial)) is None for t in refused)
    return Evidence(passed, len(tasks) + len(refused), skill_sha(skill))


def promote(skill: Skill, owner: str) -> Skill:
    if not owner.strip():
        raise PromotionError("an explicit owner is required")
    if skill.status != "candidate" or not skill.train_goals:
        raise PromotionError("only a candidate with recorded provenance can be promoted")
    ev = skill.evidence
    if ev.total < MIN_VALIDATION or ev.passed != ev.total or ev.skill_sha != skill_sha(skill):
        raise PromotionError(
            "validation evidence missing, failing, too small or not bound to this skill"
        )
    return skill._replace(status="approved", version=skill.version + 1, approved_by=owner)
