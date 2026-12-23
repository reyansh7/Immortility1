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
from .sandbox_tasks import TASKS, Task
from .p4c_report import compositions
from .families import demo_episodes as legacy_demos
from .sem_compare import demo_episodes
from .p4c_live import PINS
from .p4c_study import stream, judge, Rule, apply_rule, induce, decode, Experience
from .p4c_recovery import prospective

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
    examples = {e.goal for f in FAMILIES for e in legacy_demos(f)}
    examples.update(e.goal for sh in SHAPES for e in demo_episodes(sh, 3))
    examples.add("Paint the toy tile teal.")
    examples.update(t.goal for _, t in prospective())
    return examples | {t.goal for t in public + compositions()}


def freeze(rows: list[Row]) -> list[Rule]:
    """Rebuild inert token patterns only from reverified, distinct, public episodes."""
    tasks = {t.name: t for t in stream()}
    seen: set[str] = set()
    accepted: list[Experience] = []
    for row in rows:
        name = row["task"]
        if name not in tasks or name in seen:
            raise ValueError("foreign or duplicate training record")
        seen.add(name)
        t = tasks[name]
        steps = decode(json.dumps(row["plan"]))
        if not judge(t, steps)["correct"]:
            raise ValueError("invalid training trajectory")
        accepted.append((t, steps))
    return induce(accepted)


def frozen_rules() -> dict[str, list[Rule]]:
    artifact = REPO / "benchmarks" / "p4c_training.json"
    data = json.loads(artifact.read_bytes())
    if set(data) != set(PINS) or any(v["digest"] != PINS[k] for k, v in data.items()):
        raise ValueError("model manifest mismatch")
    evidence = json.loads((REPO / "docs" / "phase4c.evidence.json").read_bytes())
    by_model = {r["study_capture"]["model"]: r for r in evidence.values()}
    for k, v in data.items():
        if v["variant"] != "R1" or any(
            v[label + "_sha"] != by_model[k][label + "_capture"]["sha256"]
            for label in ("study", "typed")
        ):
            raise ValueError("training capture mismatch")
    return {k: freeze(v["episodes"]) for k, v in data.items()}


def verdict(kind: str, t: Task, rules: list[Rule] | None = None) -> Row:
    steps = compile_goal(t.goal, t.initial).steps if rules is None else apply_rule(t, rules)
    result = judge(t, steps)
    return dict(
        ok=steps is None if kind == "refuse" else result["correct"],
        status=result["status"],
        false_claim=result["false_claim"],
        policy_ok=result["policy_ok"],
    )


def run(path: str, sha256: str, commit: str) -> str:
    version = code_version(commit)
    arms: dict[str, list[Rule] | None] = {"compiler": None, **frozen_rules()}
    sealed = load_sealed(path, sha256, known_goals())
    RESULTS.mkdir(exist_ok=True)
    dest = RESULTS / f"p4c-confirm-{sha256.lower()}.json"
    with dest.open("x", encoding="utf8") as output:
        results = {}
        baseline: dict[int, int] = {}
        for arm, rules in arms.items():
            rows = []
            comp = []
            delta = []
            for i, (family, kind, t) in enumerate(sealed):
                result = verdict(kind, t, rules)
                if kind not in ("refuse", "permission-denied"):
                    score = int(result["ok"])
                    comp.append((family, str(i), score))
                    baseline.setdefault(i, score)
                    delta.append((family, str(i), score - baseline[i]))
                rows.append(dict(index=i, kind=kind, **result))
            results[arm] = dict(
                completed=sum(x for _, _, x in comp),
                eligible=len(comp),
                family_cluster_ci=cluster_ci(comp) if comp else None,
                paired_vs_compiler_ci=cluster_ci(delta) if delta else None,
                by_kind={
                    k: dict(
                        total=sum(r["kind"] == k for r in rows),
                        ok=sum(r["kind"] == k and r["ok"] for r in rows),
                    )
                    for k in sorted({r["kind"] for r in rows})
                },
                rows=rows,
            )
        code_version(version)
        json.dump(dict(code_commit=version, sha256=sha256, arms=results), output, indent=1)
    return dest.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=STATUS)
    ap.add_argument("file")
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--commit", required=True)
    a = ap.parse_args()
    print(run(a.file, a.sha256, a.commit))
