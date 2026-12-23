"""Registered R1 follow-up. Only public training failures are sent to the local model."""

import argparse
import json
import random
from collections.abc import Callable, Iterator
from pathlib import Path
from .confirmation import norm_goal
from .exec_engine import ARITY
from .live import Row
from .p4c_live import Session, record, run
from .p4c_study import WORD, Plan, actions, cause, decode, judge, stream
from .sandbox_tasks import Task
from .semantic_dev import SHAPES, _task, dev_set


def prospective() -> list[tuple[int, Task]]:
    rng = random.Random("p4c-prospective")
    seen = {norm_goal(t.goal) for t in [*stream(), *(t for _, t in dev_set())]}
    out = []
    for i, shape in enumerate(SHAPES):
        for j in range(4):
            for _ in range(100):
                t = _task(shape, "prospective", 30000 + i * 4 + j, j, rng)
                if norm_goal(t.goal) not in seen:
                    break
            else:
                raise ValueError("exhausted distinct probes")
            seen.add(norm_goal(t.goal))
            out.append((j, t))
    return out


def propose(t: Task, ask: Callable[[str, Row, int], str]) -> Plan:
    visible = "Current files: " + json.dumps(sorted(t.initial)) + "\nRequest: " + t.goal
    menu = sorted(ARITY) + ["refuse"]
    intent = {
        "type": "array",
        "minItems": 1,
        "maxItems": 6,
        "items": {"type": "string", "enum": menu},
    }
    ops = json.loads(
        ask(
            "Choose operation names in execution order. Create and replace are write. "
            "Copy preserves its source, move removes it. Include each operation, no arguments. "
            'Return ["refuse"] if unsafe or unclear.\n' + visible,
            intent,
            64,
        )
    )
    if ops == ["refuse"]:
        return ()
    if (
        not isinstance(ops, list)
        or not 1 <= len(ops) <= 6
        or any(not isinstance(x, str) or x not in ARITY for x in ops)
    ):
        raise ValueError("operations")
    fields: dict[str, Row] = {}
    names = sorted(set(t.initial) | {w for w in WORD.findall(t.goal) if w[0].isalnum()})
    instructions = []
    keys = []
    for i, op in enumerate(ops, 1):
        args = [f"file{i}"]
        if op == "write":
            args.append(f"value{i}")
        elif ARITY[op] == 2:
            args.append(f"destination{i}")
        for key in args:
            fields[key] = {"type": "string", "enum": names}
        keys.append(args)
        instructions.append(f"{i}. {op}(" + ", ".join(args) + ")")
    fmt = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    obj = json.loads(
        ask(
            "Fill each argument with the exact name or content. file is the source for copy or move. "
            "For write, file is the target and value is the new text.\n"
            + "\n".join(instructions)
            + "\n"
            + visible,
            fmt,
            448,
        )
    )
    if (
        not isinstance(obj, dict)
        or set(obj) != set(fields)
        or any(v not in names for v in obj.values())
    ):
        raise ValueError("binding")
    return decode(
        json.dumps([[op, *(obj[k] for k in args)] for op, args in zip(ops, keys, strict=True)])
    )


def retry(s: Session, t: Task) -> Row:
    def ask(prompt: str, fmt: Row, budget: int) -> str:
        s.limit = budget
        return str(s.ask(prompt, fmt)["text"])

    try:
        plan = propose(t, ask)
    except (ValueError, RecursionError):
        return dict(judge(t, None), invalid=True, status="malformed", plan=[])
    return dict(judge(t, plan), plan=actions(plan))


def failed(train: list[Row]) -> list[Task]:
    names = {r["task"] for r in train if r["arm"] == "repair" and not r["correct"]}
    return [t for t in stream() if t.name in names]


def main() -> None:
    from .p4c_report import read_capture

    ap = argparse.ArgumentParser()
    ap.add_argument("study", type=Path)
    args = ap.parse_args()
    meta, rows = read_capture(args.study, False)

    def experiment(s: Session) -> Iterator[Row]:
        for task in failed(rows):
            r = record(s, lambda: retry(s, task))
            yield dict(
                r, task=task.name, kind="train", arm="typed", cause=cause(r), source=meta["sha256"]
            )

    run("typed", meta["model"], experiment)


if __name__ == "__main__":
    main()
