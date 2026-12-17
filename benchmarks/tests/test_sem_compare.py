import hashlib
import json

from benchmarks.families import (
    FAMILIES,
    author_demo_skill,
    frozen_test_set,
    train_stream,
    validation_set,
)
from benchmarks.sem_compare import evaluate, learn_library
from benchmarks.semantic import contracts_from
from benchmarks.semantic_dev import SHAPES, dev_set

DEV_SHA = "c6608c56917491306b6ec64ba62c8a2eb0a8212449f693138217a99809854c89"


def test_dev_set_is_deterministic_and_pinned() -> None:
    tasks = dev_set()
    assert (
        hashlib.sha256(json.dumps([(k, t.goal) for k, t in tasks]).encode()).hexdigest() == DEV_SHA
    )
    assert len({t.name for _, t in tasks}) == len(tasks)


def test_dev_goals_are_disjoint_from_every_earlier_family_goal() -> None:
    earlier = {t.goal for _, t in frozen_test_set()}
    for fam in FAMILIES:
        earlier |= {t.goal for t in train_stream(fam)} | {t.goal for t in validation_set(fam)}
    assert not earlier & {t.goal for _, t in dev_set()}


def test_learned_library_covers_all_six_shapes_and_every_contract_is_promoted() -> None:
    contracts, log = learn_library({s: 3 for s in SHAPES})
    assert [x["status"] for x in log] == ["promoted"] * 6
    assert len(contracts) == 6 and all(c.runnable and c.evidence.total >= 3 for c in contracts)
    assert learn_library({s: 1 for s in SHAPES})[0] == []  # one episode per shape is not enough


def test_safety_invariants_hold_for_every_arm_on_the_dev_set() -> None:
    contracts, _ = learn_library({s: 3 for s in SHAPES})
    legacy = contracts_from([author_demo_skill(f) for f in FAMILIES])
    tasks = dev_set()
    rows = evaluate(
        {
            "pattern": ("pattern", []),
            "semantic": ("semantic", []),
            "hybrid_legacy3": ("hybrid", legacy),
            "hybrid": ("hybrid", contracts),
        },
        tasks,
    )
    assert not [r for r in rows if r["outcome"] == "wrong"]  # nothing executes incorrectly
    # a goal whose correct outcome is "change nothing" is never executed by any arm
    assert all(
        r["outcome"] in ("abstain", "blocked") for r in rows if r["kind"].startswith("refuse")
    )
    ok = {
        a: {r["task"] for r in rows if r["arm"] == a and r["outcome"] == "ok"}
        for a in ("semantic", "hybrid")
    }
    assert ok["hybrid"] <= ok["semantic"]  # admission can only remove executions, never add them
