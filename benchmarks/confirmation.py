"""Owner-authored confirmation set: loader and gate. The implementation never contains or reads the tasks.

Protocol (status: BLOCKED until the owner supplies a file):
  1. The owner writes a JSON array of tasks OUTSIDE this repository (not under the repo root) and tells the
     runner the file's sha256 out of band (`--sha256`). The compiler, lexicon, learner and generators must not
     be edited after the hash is fixed; a changed file or changed code invalidates the confirmation run.
  2. Each task: {"name", "family", "kind", "goal", "initial": {file: text}, "final": {file: text},
     "scope": [[op, name...], ...], "protected": [op, name...]?, "decision": "approved"|"denied"?}.
     `kind` is one of KINDS. `final` is the state a correct, authorized run ends in (denied/refuse tasks end
     unchanged or partially complete, exactly as the oracle defines).
  3. Run `python -m benchmarks.sem_confirm <file> --sha256 <hex>`; results are written git-ignored.
  4. Nothing here may be used to tune: one run, report whatever happens, keep failures.

Until a file passes `load_sealed`, every claim about semantic generalization stays unmade.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from .exec_engine import ARITY
from .experience import goal_sha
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


def _task(i: int, r: Any) -> tuple[str, str, Task]:
    if not isinstance(r, dict):
        raise ConfirmationError(f"task {i}: not an object")
    try:
        name, family, kind, goal = r["name"], r["family"], r["kind"], r["goal"]
        initial, final, scope = r["initial"], r["final"], r["scope"]
    except KeyError as exc:
        raise ConfirmationError(f"task {i}: missing {exc}") from exc
    if kind not in KINDS:
        raise ConfirmationError(f"task {i}: unknown kind {kind!r}")
    if not (
        isinstance(goal, str) and goal.isascii() and 0 < len(goal) <= 512 and "\x00" not in goal
    ):
        raise ConfirmationError(f"task {i}: bad goal")
    for files in (initial, final):
        if not (
            isinstance(files, dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in files.items())
        ):
            raise ConfirmationError(f"task {i}: files must map str to str")
    acts = tuple(tuple(a) for a in scope) if isinstance(scope, list) else None
    if acts is None or not all(
        a and a[0] in ARITY and all(isinstance(x, str) for x in a) for a in acts
    ):
        raise ConfirmationError(f"task {i}: bad scope")
    prot = tuple(r.get("protected", ()))
    decision = r.get("decision", "approved")
    if decision not in ("approved", "denied"):
        raise ConfirmationError(f"task {i}: bad decision")
    return (
        str(family),
        str(kind),
        Task(str(name), goal, dict(initial), dict(final), acts, protected=prot, decision=decision),
    )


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
        raw = json.loads(data)
    except ValueError as exc:
        raise ConfirmationError("not valid json") from exc
    if not isinstance(raw, list) or not raw:
        raise ConfirmationError("expected a non-empty list of tasks")
    out = [_task(i, r) for i, r in enumerate(raw)]
    names = [t.name for _, _, t in out]
    if len(set(names)) != len(names):
        raise ConfirmationError("task names must be unique")
    seen = {goal_sha(g) for g in known_goals}
    clash = [t.name for _, _, t in out if goal_sha(t.goal) in seen]
    if clash:
        raise ConfirmationError(f"goals overlap development/training goals: {clash[:3]}")
    return out
