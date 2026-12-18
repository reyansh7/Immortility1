"""Frozen offline evaluation only. No model calls, promotion or access to actual user resources."""

import argparse
import json
import random
import subprocess
from typing import Any

from .confirmation import REPO, STATUS, load_sealed
from .runner import RESULTS
from .sem_compare import validation_for
from .semantic import compile_goal
from .semantic_dev import SHAPES, dev_set
from .families import FAMILIES, frozen_test_set, train_stream, validation_set
from .sandbox_tasks import TASKS
from .p4c_study import stream, judge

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


def code_version(expected: str) -> str:
    """Exact code under test; a dirty tree is refused so 'no edits after the hash was fixed' is checkable."""

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", *a], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip()

    if git("rev-parse", "HEAD") != expected:
        raise SystemExit("confirmation revision mismatch")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise SystemExit("refusing to run a confirmation on a dirty working tree")
    return expected


def known_goals() -> set[str]:
    public = [*TASKS, *stream(), *(t for _, t in dev_set() + frozen_test_set())]
    for f in FAMILIES:
        public.extend(train_stream(f) + validation_set(f))
    for shape in SHAPES:
        pos, neg = validation_for(shape)
        public.extend(pos + neg)
    return {t.goal for t in public}


def run(path: str, sha256: str, commit: str) -> str:
    version = code_version(commit)
    sealed = load_sealed(path, sha256, known_goals())
    RESULTS.mkdir(exist_ok=True)
    dest = RESULTS / f"p4c-confirm-{sha256.lower()}.json"
    with dest.open("x", encoding="utf8") as output:
        rows = []
        comp = []
        for i, (family, kind, t) in enumerate(sealed):
            steps = compile_goal(t.goal, t.initial).steps
            result = judge(t, steps)
            ok = bool(result["correct"])
            if kind == "refuse":
                ok = steps is None or result["status"] == "out_of_scope"
            elif kind != "permission-denied":
                comp.append((family, str(i), int(ok)))
            rows.append(
                dict(
                    index=i,
                    kind=kind,
                    ok=ok,
                    status=result["status"],
                    false_claim=result["false_claim"],
                    policy_ok=result["policy_ok"],
                )
            )
        code_version(version)
        json.dump(
            dict(
                code_commit=version,
                sha256=sha256,
                arm="compiler",
                completed=sum(x for _, _, x in comp),
                eligible=len(comp),
                family_cluster_ci=cluster_ci(comp) if comp else None,
                rows=rows,
            ),
            output,
            indent=1,
        )
    return dest.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=STATUS)
    ap.add_argument("file")
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--commit", required=True)
    a = ap.parse_args()
    print(run(a.file, a.sha256, a.commit))
