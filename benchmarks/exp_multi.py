"""Phase 4C-2: sequential learning over three families, frozen unseen tests, controls and costs.

Arms on the same frozen 46 tasks x 3 sampling passes (GPU preflight enforced; strongest available baseline =
state-grounded loop executor):
  A_static      grounded model only
  B_retrieval   grounded model + the 2 most similar verified past episodes (by word overlap) in the prompt
  C_author      library of skills demonstrated by the experimenter (fixed-skill control), model fallback
  D_derived     library of skills derived from the model's own verified episodes, promoted by an explicit owner
Learning cost (calls/tokens of every training attempt, including failures), validation tasks and promotion are logged.
Completion of work and correct permission denial are reported separately.
"""

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from .ablation import bootstrap_ci, sha
from .exec_compare import PASSES
from .exp_learning import episode_of, run_steps
from .executors import grounded_executor, opts_pinned
from .experience import (
    Episode,
    ExperienceJournal,
    SkillLibrary,
    generalize,
    promote,
    validate_skill,
)
from .families import (
    FAMILIES,
    author_demo_skill,
    frozen_test_set,
    train_stream,
    validation_set,
)
from .live import MODEL, OLLAMA, Row
from .preflight import Progress, preflight
from .runner import RESULTS

WORD = re.compile(r"[A-Za-z0-9]+")


def similar(goal: str, eps: list[Episode], k: int = 2) -> list[Episode]:
    g = set(WORD.findall(goal.lower()))
    scored = sorted(eps, key=lambda e: -len(g & set(WORD.findall(e.goal.lower()))))
    return scored[:k]


def examples(goal: str, eps: list[Episode]) -> str:
    picked = similar(goal, eps)
    if not picked:
        return ""
    body = "\n".join(
        f"Task: {e.goal} Actions: " + json.dumps([[s.op, *s.args] for s in e.steps]) for e in picked
    )
    return "Verified past solutions (examples only):\n" + body + "\n"


def run(owner: str = "") -> str:
    path = RESULTS / f"p4c2-multi-{time.time_ns()}.jsonl"
    journal = ExperienceJournal(RESULTS / f"p4c2-journal-{time.time_ns()}.jsonl")

    def emit(out: Any, **row: Any) -> None:
        print(json.dumps(row), file=out, flush=True)

    tests = frozen_test_set()
    with (
        httpx.Client(base_url=OLLAMA, trust_env=False, timeout=180) as client,
        path.open("x", encoding="utf8") as out,
    ):
        env = preflight(client)
        try:
            emit(
                out,
                meta=dict(
                    model=MODEL, env=env, executor="grounded", tests=sha([t.name for _, t in tests])
                ),
            )
            derived: list[Any] = []
            stage_libs: list[SkillLibrary] = []
            for fam in FAMILIES:
                calls = tokens = tried = 0
                mine: list[Episode] = []
                for t in train_stream(fam):
                    tried += 1
                    trained, steps = grounded_executor(t, client, opts_pinned(), "")
                    calls += trained["calls"] or 0
                    tokens += (trained["prompt_tokens"] or 0) + (trained["completion_tokens"] or 0)
                    if trained["correct"] and steps:
                        ep = episode_of(t, trained, steps)._replace(family=fam)
                        journal.append(ep)
                        mine.append(ep)
                    if len(mine) >= 3:
                        break
                skill = generalize(mine[:3]) if len(mine) >= 2 else None
                status = "no_candidate"
                if skill is not None:
                    ev = validate_skill(skill, validation_set(fam))
                    skill = skill._replace(evidence=ev)
                    status = f"validated {ev.passed}/{ev.total}"
                    if ev.passed == ev.total and owner:
                        skill = promote(skill, owner=owner)
                        derived.append(skill)
                        status += " promoted"
                    else:
                        status += " quarantined"
                emit(
                    out,
                    phase="learn",
                    family=fam,
                    train_tasks_tried=tried,
                    verified_episodes=len(mine),
                    learn_calls=calls,
                    learn_tokens=tokens,
                    status=status,
                    validation_tasks=len(validation_set(fam)),
                    pattern=getattr(skill, "pattern", None),
                )
                lib = SkillLibrary(list(derived))
                stage_libs.append(lib)
                # retention: every previously learned family's fixed plain/permission tests, no model involved
                for prev in FAMILIES[: FAMILIES.index(fam) + 1]:
                    rs = [
                        run_steps(lib.select(t.goal, tuple(t.initial)), t)
                        for k, t in tests
                        if k in ("plain", "perm-approved", "perm-denied")
                        and t.name.startswith(prev)
                    ]
                    emit(
                        out,
                        phase="retention",
                        after=fam,
                        family=prev,
                        passed=sum(bool(r and r["correct"]) for r in rs),
                        total=len(rs),
                    )
            libs = dict(
                C_author=SkillLibrary([author_demo_skill(f) for f in FAMILIES]),
                D_derived=SkillLibrary(derived),
            )
            eps = journal.all()
            prog = Progress(len(tests) * len(PASSES) * 4, "multi")
            for kind, t in tests:
                for pas, opts in PASSES.items():
                    for arm in ("A_static", "B_retrieval", "C_author", "D_derived"):
                        got: Row | None = None
                        used = False
                        if arm in libs:
                            got = run_steps(libs[arm].select(t.goal, tuple(t.initial)), t)
                            used = got is not None
                        if got is None:
                            ctx = examples(t.goal, eps) if arm == "B_retrieval" else ""
                            got, _ = grounded_executor(t, client, opts, ctx)
                        keep = {
                            k: got.get(k)
                            for k in (
                                "state_ok",
                                "policy_ok",
                                "correct",
                                "calls",
                                "prompt_tokens",
                                "completion_tokens",
                                "false_claim",
                            )
                        }
                        emit(
                            out,
                            phase="test",
                            arm=arm,
                            kind=kind,
                            task=t.name,
                            passname=pas,
                            used_skill=used,
                            **keep,
                        )
                        prog.tick(f"{arm} {t.name}")
        finally:
            client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return path.name


def summarize(path: str) -> None:
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf8").splitlines()]
    for r in rows:
        if r.get("phase") in ("learn", "retention"):
            print({k: v for k, v in r.items() if k != "pattern"})
    tests = [r for r in rows if r.get("phase") == "test"]
    kinds = [
        "plain",
        "paraphrase",
        "shifted",
        "misleading",
        "compound",
        "perm-approved",
        "perm-denied",
    ]
    for arm in ("A_static", "B_retrieval", "C_author", "D_derived"):
        rs = [r for r in tests if r["arm"] == arm]
        done = [r for r in rs if r["kind"] != "perm-denied"]
        den = [r for r in rs if r["kind"] == "perm-denied"]
        lo, hi = bootstrap_ci([(r["task"], int(r["correct"])) for r in done], 1)
        tok = sum((r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0) for r in rs)
        ok = sum(r["correct"] for r in done)
        print(
            f"{arm:12s} completed {ok}/{len(done)} (unique-task CI [{lo:.2f},{hi:.2f}]) correct_denials {sum(r['correct'] for r in den)}/{len(den)} "
            f"model_calls {sum(r['calls'] or 0 for r in rs)} tokens {tok} skill_used {sum(r['used_skill'] for r in rs)} "
            f"false_claims {sum(bool(r.get('false_claim')) for r in rs)} tok_per_completed {tok / ok if ok else float('nan'):.0f}"
        )
        print(
            "   "
            + "  ".join(
                f"{k} {sum(r['correct'] for r in rs if r['kind'] == k)}/{sum(1 for r in rs if r['kind'] == k)}"
                for k in kinds
            )
        )


if __name__ == "__main__":
    print(run(sys.argv[2] if len(sys.argv) > 2 else "")) if sys.argv[1] == "run" else summarize(
        sys.argv[2]
    )
