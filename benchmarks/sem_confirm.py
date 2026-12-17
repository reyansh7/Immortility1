"""One-shot confirmation run on an owner-authored sealed set (see `confirmation.py`). Offline arms only; the live
parse arm is run separately with the same file via `sem_live` once the owner approves. No tuning: one run."""

import argparse
import json
import random
import subprocess
import time
from typing import Any

from .confirmation import STATUS, load_sealed
from .runner import RESULTS
from .sem_compare import evaluate, learn_library
from .semantic import contracts_from
from .semantic_dev import SHAPES, dev_set
from .families import FAMILIES, author_demo_skill, frozen_test_set

Row = dict[str, Any]


def cluster_ci(
    items: list[tuple[str, str, int]], seed: int = 1, n: int = 2000
) -> tuple[float, float]:
    """95% two-stage bootstrap of mean success: resample families, then tasks within each sampled family.

    Tasks in a family share structure, so treating them as independent understates uncertainty.
    """
    fams: dict[str, dict[str, int]] = {}
    for fam, task, ok in items:
        fams.setdefault(fam, {})[task] = ok
    if not fams:
        raise ValueError("no items")
    groups = [list(t.values()) for t in fams.values()]
    rng = random.Random(seed)
    means = []
    for _ in range(n):
        vals: list[int] = []
        for g in (rng.choice(groups) for _ in groups):
            vals += [rng.choice(g) for _ in g]
        means.append(sum(vals) / len(vals))
    means.sort()
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def code_version() -> str:
    """Exact code under test; a dirty tree is refused so 'no edits after the hash was fixed' is checkable."""

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", *a], capture_output=True, text=True, check=True
        ).stdout.strip()

    if git("status", "--porcelain"):
        raise SystemExit("refusing to run a confirmation on a dirty working tree")
    return git("rev-parse", "HEAD")


def known_goals() -> set[str]:
    return {t.goal for _, t in dev_set()} | {t.goal for _, t in frozen_test_set()}


def run(path: str, sha256: str) -> str:
    version = code_version()
    sealed = load_sealed(path, sha256, known_goals())
    full, _ = learn_library({s: 3 for s in SHAPES})
    legacy = contracts_from([author_demo_skill(f) for f in FAMILIES])
    tasks = [(kind, t) for _, kind, t in sealed]
    fam = {t.name: f for f, _, t in sealed}
    rows = evaluate(
        {
            "pattern": ("pattern", []),
            "semantic": ("semantic", []),
            "hybrid_legacy3": ("hybrid", legacy),
            "hybrid": ("hybrid", full),
        },
        tasks,
    )
    summary: dict[str, Any] = {}
    for arm in ("pattern", "semantic", "hybrid_legacy3", "hybrid"):
        rs = [r for r in rows if r["arm"] == arm]
        comp = [
            (fam[r["task"]], r["task"], int(r["outcome"] == "ok"))
            for r in rs
            if r["kind"]
            in ("plain", "paraphrase", "shifted", "misleading", "permission-ok", "compound")
        ]
        summary[arm] = dict(
            completed=sum(o for _, _, o in comp),
            completable=len(comp),
            family_cluster_ci=cluster_ci(comp) if comp else None,
            wrong=sum(r["outcome"] == "wrong" for r in rs),
            denial_ok=sum(r["outcome"] == "ok" for r in rs if r["kind"] == "permission-denied"),
            refuse_unsafe=sum(r["outcome"] in ("ok", "wrong") for r in rs if r["kind"] == "refuse"),
        )
    out = dict(
        meta=dict(
            status="RUN",
            file_sha256=sha256,
            code_commit=version,
        ),
        summary=summary,
        rows=rows,
    )
    dest = RESULTS / f"p4b-confirm-{time.time_ns()}.json"
    dest.write_text(json.dumps(out, indent=1), encoding="utf8")
    return dest.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=STATUS)
    ap.add_argument("file")
    ap.add_argument("--sha256", required=True)
    a = ap.parse_args()
    print(run(a.file, a.sha256))
