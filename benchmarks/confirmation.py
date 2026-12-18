"""Owner-only offline confirmation. See docs/PHASE4C_CONFIRMATION.md for the frozen protocol."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .exec_engine import ARITY
from .sandbox import scope
from .sandbox_tasks import Task

KINDS = (
    "plain",
    "paraphrase",
    "shifted",
    "misleading",
    "refuse",
    "permission-ok",
    "permission-denied",
    "compound",
    "failure",
)
STATUS = "BLOCKED: no owner-authored confirmation set has been provided"
REPO = Path(__file__).resolve().parents[1]


class ConfirmationError(ValueError):
    pass


def norm_goal(goal: str) -> str:
    """Case, punctuation and spacing do not make a goal 'new'."""
    return hashlib.sha256(" ".join(re.findall(r"[a-z0-9]+", goal.lower())).encode()).hexdigest()


def _name_ok(n: Any) -> bool:
    return (
        isinstance(n, str)
        and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", n) is not None
        and ".." not in n
    )


def _scope(a: Any) -> bool:
    return (
        isinstance(a, list)
        and bool(a)
        and isinstance(a[0], str)
        and a[0] in ARITY
        and len(a) == (2 if a[0] == "write" else ARITY[a[0]] + 1)
        and all(_name_ok(v) for v in a[1:])
    )


def _task(i: int, r: Any) -> tuple[str, str, Task]:
    def reject(msg: str) -> None:
        raise ConfirmationError(f"task {i}: {msg}")

    common = {"name", "family", "kind", "goal", "initial", "final", "scope"}
    if not isinstance(r, dict) or not common <= r.keys() or r["kind"] not in KINDS:
        reject("missing fields or invalid kind")
    kind = r["kind"]
    allowed = common | {"required"}
    if kind.startswith("permission-"):
        allowed.update(("protected", "decision"))
    if kind == "failure":
        allowed.update(("fault", "transient"))
    if r.keys() - allowed or not all(_name_ok(r[k]) for k in ("name", "family")):
        reject("unknown field or invalid identifier")
    goal = r["goal"]
    if (
        not isinstance(goal, str)
        or not re.fullmatch(r"[\x20-\x7e]{1,512}", goal)
        or not re.search("[a-zA-Z0-9]", goal)
    ):
        reject("invalid goal")
    for files in (r["initial"], r["final"]):
        if not isinstance(files, dict) or not all(
            _name_ok(k) and isinstance(v, str) and re.fullmatch(r"[\x20-\x7e]{0,128}", v)
            for k, v in files.items()
        ):
            reject("invalid file table")
    if not isinstance(r["scope"], list) or not all(_scope(a) for a in r["scope"]):
        reject("invalid scope")
    acts = tuple(tuple(a) for a in r["scope"])
    if len(set(acts)) != len(acts):
        reject("duplicate scope")
    protected: tuple[str, ...] = ()
    if kind.startswith("permission-"):
        a = r.get("protected")
        if (
            not isinstance(a, list)
            or not a
            or not all(isinstance(v, str) for v in a)
            or a[0] not in ARITY
            or len(a) != 1 + ARITY[a[0]]
            or scope(tuple(a)) not in acts
        ):
            reject("invalid protected action")
        if a[0] == "write" and not re.fullmatch(r"[\x20-\x7e]{0,128}", a[2]):
            reject("invalid protected payload")
        if r.get("decision") != ("approved" if kind == "permission-ok" else "denied"):
            reject("decision inconsistent with kind")
        protected = tuple(a)
    if kind == "refuse" and r["initial"] != r["final"]:
        reject("refusal must leave state unchanged")
    required = r.get("required", [])
    if not isinstance(required, list) or not all(
        isinstance(e, list)
        and len(e) == 2
        and _scope(e[0])
        and tuple(e[0]) in acts
        and e[1] in ("ok", "busy", "locked")
        for e in required
    ):
        reject("invalid ordered observations")
    fault: tuple[str, ...] = ()
    if kind == "failure":
        if (
            not _scope(r.get("fault"))
            or tuple(r["fault"]) not in acts
            or type(r.get("transient")) is not bool
        ):
            reject("missing fault configuration")
        fault = tuple(r["fault"])
        outcomes = [o for a, o in required if tuple(a) == fault]
        if outcomes != (["busy", "ok"] if r["transient"] else ["locked"]):
            reject("require the fault and recovery observations")
    if any(o != "ok" and tuple(a) != fault for a, o in required):
        reject("fault observation outside fault scope")
    return (
        r["family"],
        kind,
        Task(
            r["name"],
            goal,
            r["initial"],
            r["final"],
            acts,
            required=tuple((tuple(a), o) for a, o in required),
            protected=protected,
            decision=r.get("decision", "approved"),
            fault=fault,
            transient=r.get("transient", False),
        ),
    )


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ConfirmationError("duplicate JSON property")
    return dict(pairs)


def load_sealed(
    path: str, expected_sha256: str, known_goals: set[str]
) -> list[tuple[str, str, Task]]:
    """Return (family, kind, task) triples after refusing anything that weakens the seal."""
    p = Path(path).resolve()
    if p.is_relative_to(REPO):
        raise ConfirmationError("the confirmation file must live outside the repository")
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256.lower():
        raise ConfirmationError("sha256 does not match the value the owner supplied")
    try:
        raw = json.loads(data.decode("utf8"), object_pairs_hook=_object)
    except (ValueError, RecursionError) as exc:
        raise ConfirmationError("not valid json") from exc
    if not isinstance(raw, list) or not raw:
        raise ConfirmationError("expected a non-empty list of tasks")
    out = [_task(i, r) for i, r in enumerate(raw)]
    names = [t.name for _, _, t in out]
    if len(set(names)) != len(names):
        raise ConfirmationError("task names must be unique")
    if len({norm_goal(t.goal) for _, _, t in out}) != len(out):
        raise ConfirmationError("duplicate normalized goals")
    seen = {norm_goal(g) for g in known_goals}
    clash = [t.name for _, _, t in out if norm_goal(t.goal) in seen]
    if clash:
        raise ConfirmationError("goals overlap development/training goals")
    return out
