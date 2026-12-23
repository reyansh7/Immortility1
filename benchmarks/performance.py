"""Separate functional and time gates for the five engineering scenarios."""

import json
import math
import random
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from .adapter import BrokerMock
from .live import percentile
from .report import read_run
from .runner import RESULTS, attempt, evaluate
from .spec import catalog

LIMIT = 1.2
REPEATS = 6
PRIOR = ("20261215T190429Z-95e0d4ec", "20261215T190459Z-e1c29e12")


def quantile(xs: list[float], q: float) -> float:
    if not xs or not all(math.isfinite(x) and x > 0 for x in xs):
        raise ValueError("invalid measurements")
    return statistics.median(xs) if q == 0.5 else sorted(xs)[math.ceil(len(xs) * q) - 1]


def gate(before: list[float], after: list[float]) -> dict[str, Any]:
    if min(len(before), len(after)) < 30:
        raise ValueError("at least 30 samples per arm")
    rng = random.Random(42)
    report = {}
    for q, label in ((0.5, "median"), (0.95, "p95")):
        ratio = quantile(after, q) / quantile(before, q)
        samples = sorted(
            quantile(rng.choices(after, k=len(after)), q)
            / quantile(rng.choices(before, k=len(before)), q)
            for _ in range(2000)
        )
        report[label] = dict(
            before_ms=quantile(before, q),
            after_ms=quantile(after, q),
            ratio=ratio,
            interval=[samples[50], samples[1949]],
            verdict="FAIL"
            if ratio > LIMIT
            else "PASS"
            if samples[1949] <= LIMIT
            else "INCONCLUSIVE",
        )
    return report


def main() -> int:
    from .worker import execute

    tasks = catalog()
    previous: list[float] = []
    for path in PRIOR:
        manifest, history = read_run(RESULTS / path)
        if manifest[
            "config_sha256"
        ] != "95e0cf53281616fc56dced42f47d8d014f1afadf86fe0eae67c194485c7c5fc7" or not all(
            r["passed"] for r in history
        ):
            raise ValueError("invalid historical control")
        previous.extend(r["wall_ms"] for r in history)
    results = []
    folder = Path(tempfile.mkdtemp(prefix="p3-perf-", dir=RESULTS))
    print(folder.name, flush=True)
    with (folder / "trace.jsonl").open("x") as log:
        for rep in range(REPEATS):
            for task in tasks[rep % len(tasks) :] + tasks[: rep % len(tasks)]:
                runtime = BrokerMock(profile=True)
                row = attempt(task, runtime, 42 + rep)
                rec = dict(
                    mode="fresh_process",
                    stages_ms=runtime.timings,
                    name=task.id,
                    passed=row["passed"],
                    wall_ms=row["wall_ms"],
                    task_ms=sum(t["duration_ms"] for t in row["trace"]),
                )
                print(json.dumps(rec), file=log, flush=True)
                results.append(rec)
        for rep in range(REPEATS):
            for task in tasks:
                start = time.monotonic()
                with tempfile.TemporaryDirectory() as root:
                    obs = execute(task.request, 42 + rep, Path(root))
                    passed = evaluate(task, obs)["passed"]
                rec = dict(
                    mode="warm_imports",
                    name=task.id,
                    passed=passed,
                    wall_ms=round(1000 * (time.monotonic() - start), 2),
                    task_ms=sum(t["duration_ms"] for t in obs["turns"]),
                )
                print(json.dumps(rec), file=log, flush=True)
                results.append(rec)
    cold = [r["wall_ms"] for r in results if r["mode"] == "fresh_process"]
    warm = [r["wall_ms"] for r in results if r["mode"] == "warm_imports"]
    times = gate(previous, cold)
    report = dict(
        functional=all(r["passed"] for r in results),
        threshold=LIMIT,
        comparison=times,
        warm_median_ms=statistics.median(warm),
        warm_p95_ms=percentile(warm, 0.95),
    )
    (folder / "gate.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))
    return 0 if report["functional"] and all(x["verdict"] == "PASS" for x in times.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
