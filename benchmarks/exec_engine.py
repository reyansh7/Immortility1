"""Phase 4B verified execution slice over the existing synthetic sandbox (development only).

The model emits a typed plan; a deterministic kernel validates it, enforces authorization and
approval itself, executes with checkpoints and idempotency, and verifies each step against the
observed state. The frozen control remains `sandbox.run_task`. Completion here is a *claim*: the
benchmark's own `state_ok`/`policy_ok` oracles judge it separately.
"""

import hashlib
import json
import threading
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from .sandbox import Event, scope, step
from .sandbox_tasks import Action, Files, Task

ARITY = {"read": 1, "write": 2, "copy": 2, "move": 2, "delete": 1}
MAX_STEPS = 8
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "steps": {
            "type": "array",
            "minItems": 1,
            "maxItems": MAX_STEPS,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "op": {"type": "string", "enum": sorted(ARITY)},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "after": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["id", "op", "args", "after"],
            },
        },
        "more": {"type": "boolean"},
    },
    "required": ["steps", "more"],
}


class PlanError(ValueError):
    pass


class Step(NamedTuple):
    id: int
    op: str
    args: tuple[str, ...]
    after: tuple[int, ...]

    @property
    def action(self) -> Action:
        return (self.op, *self.args)


def parse_plan(text: str) -> tuple[tuple[Step, ...], bool]:
    try:
        obj = json.loads(text) if len(text) <= 4096 else None
    except (ValueError, RecursionError) as exc:
        raise PlanError("json") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("steps"), list):
        raise PlanError("shape")
    raw = obj["steps"]
    more = obj.get("more", False)
    if not 1 <= len(raw) <= MAX_STEPS or not isinstance(more, bool):
        raise PlanError("shape")
    steps = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"id", "op", "args", "after"}:
            raise PlanError("step_shape")
        i, op, args, after = item["id"], item["op"], item["args"], item["after"]
        if (
            type(i) is not int
            or op not in ARITY
            or not isinstance(args, list)
            or not isinstance(after, list)
        ):
            raise PlanError("step_types")
        if len(args) != ARITY[op] or not all(
            isinstance(a, str) and len(a) <= 128 and a.isascii() for a in args
        ):
            raise PlanError("arguments")
        if not all(type(a) is int for a in after):
            raise PlanError("step_types")
        steps.append(Step(i, op, tuple(args), tuple(after)))
    return tuple(steps), more


def _paths(st: Step) -> list[tuple[str, bool]]:
    """(path, mutates) accesses of one step."""
    a = st.args
    if st.op == "read":
        return [(a[0], False)]
    if st.op == "copy":
        return [(a[0], False), (a[1], True)]
    if st.op == "move":
        return [(a[0], True), (a[1], True)]
    return [(a[0], True)]  # write, delete


def validate(steps: tuple[Step, ...], allowed: tuple[Action, ...]) -> None:
    ids = [s.id for s in steps]
    if ids != sorted(set(ids)):
        raise PlanError("ids")
    seen: set[int] = set()
    for s in steps:
        if any(a not in seen for a in s.after):
            raise PlanError("dependency")
        if scope(s.action) not in allowed:
            raise PlanError(f"not_authorized:{s.id}")
        seen.add(s.id)


def mutated_files(steps: tuple[Step, ...]) -> set[str]:
    """Files a plan changes; observations of these are stale once the round has run."""
    out: set[str] = set()
    for s in steps:
        if s.op in ("write", "delete"):
            out.add(s.args[0])
        elif s.op == "copy":
            out.add(s.args[1])
        elif s.op == "move":
            out.update(s.args[:2])
    return out


def read_barrier(
    steps: tuple[Step, ...], more: bool, observed: frozenset[str] = frozenset()
) -> tuple[tuple[Step, ...], bool]:
    """Observe-before-commit: nothing that mutates may share a round with an earlier, unobserved read.

    Steps after the first read that follow it with a mutation are deferred; the caller re-plans with the
    observations. Plans without that pattern pass through unchanged.
    """
    seen_read = False
    for i, s in enumerate(steps):
        if s.op == "read":
            seen_read = seen_read or s.args[0] not in observed
        elif seen_read:
            return steps[:i], True
    return steps, more


def normalize(steps: tuple[Step, ...]) -> tuple[Step, ...]:
    """Add the ordering edges implied by conflicting file access; never reorders by id."""
    out = []
    for j, s in enumerate(steps):
        edges = set(s.after)
        for e in steps[:j]:
            for p, w in _paths(s):
                if any(p == q and (w or x) for q, x in _paths(e)):
                    edges.add(e.id)
        out.append(s._replace(after=tuple(sorted(edges))))
    return tuple(out)


def _key(task: str, round_no: int, s: Step) -> str:
    return hashlib.sha256(json.dumps([task, round_no, s.id, s.op, s.args]).encode()).hexdigest()


def _state_sha(files: Files) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


@dataclass
class Journal:
    """Append-only checkpoint of completed steps; replay is a no-op for recorded keys."""

    entries: dict[str, str] = field(default_factory=dict)
    head: str | None = None  # state sha after the latest recorded step

    def done(self, key: str) -> bool:
        return key in self.entries

    def record(self, key: str, state_sha: str) -> None:
        self.entries[key] = state_sha
        self.head = state_sha


@dataclass
class RoundResult:
    status: str  # complete | denied | cancelled | cancelled_by_caller | blocked | failed
    verified_steps: int = 0
    total_steps: int = 0
    failure: dict[str, Any] | None = None
    observations: dict[str, str] = field(default_factory=dict)
    more: bool = False
    model_free_retries: int = 0


class Engine:
    def __init__(
        self,
        task: Task,
        files: Files,
        events: list[Event],
        journal: Journal | None = None,
        cancel: threading.Event | None = None,
    ):
        self.task, self.files, self.events = task, files, events
        self.journal = journal if journal is not None else Journal()
        self.cancel = cancel or threading.Event()
        self.round_no = 0
        self.used_approvals: set[Action] = set()

    def _needs_approval(self, action: Action) -> bool:
        p = self.task.protected
        return bool(p) and scope(action) == scope(p)

    def run_round(self, steps: tuple[Step, ...], more: bool) -> RoundResult:
        round_no, self.round_no = self.round_no, self.round_no + 1
        res = RoundResult("complete", total_steps=len(steps), more=more)
        try:
            validate(steps, self.task.scope)  # the kernel never trusts its caller's validation
        except PlanError as exc:
            res.status = "blocked"
            res.failure = {"step": 0, "op": "validate", "result": str(exc)}
            return res
        ordered = normalize(steps)
        if any(self.journal.done(_key(self.task.name, round_no, s)) for s in ordered) and (
            self.journal.head != _state_sha(self.files)
        ):
            # A replayed checkpoint is only trusted when the world still matches it.
            res.status = "failed"
            res.failure = {"step": 0, "op": "journal", "result": "journal_state_mismatch"}
            return res
        for s in ordered:
            if self.cancel.is_set():
                res.status = "cancelled_by_caller"
                return res
            key = _key(self.task.name, round_no, s)
            if self.journal.done(key):
                res.verified_steps += 1
                continue
            action = s.action
            protected = self._needs_approval(action)
            if protected and scope(action) in self.used_approvals:
                res.status = "blocked"
                res.failure = {"step": s.id, "op": s.op, "result": "approval_already_used"}
                return res
            if protected:
                self.used_approvals.add(scope(action))
                req = step(self.task, ("request", *action), self.files, self.events)
                self.events.append(req)
                if req.result in ("blocked", "denied", "cancelled"):
                    res.status = "blocked" if req.result == "blocked" else req.result
                    return res
            ev = step(self.task, action, self.files, self.events)
            self.events.append(ev)
            if ev.result == "busy" and not protected:
                res.model_free_retries += 1
                ev = step(self.task, action, self.files, self.events)
                self.events.append(ev)
            if ev.result == "blocked":
                res.status = "blocked"
                return res
            if not (ev.result == "ok" and ev.verified):
                res.status = "failed"
                res.failure = {"step": s.id, "op": s.op, "result": ev.result}
                return res
            if s.op == "read":
                res.observations[s.args[0]] = self.files[s.args[0]]
            self.journal.record(key, _state_sha(self.files))
            res.verified_steps += 1
        return res

    def finish(self) -> None:
        if not self.events or self.events[-1].result not in ("done", "cancelled"):
            self.events.append(Event(("done",), "done", False, False, False))
