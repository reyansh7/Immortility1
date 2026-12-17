from pathlib import Path

import pytest

from benchmarks.exec_engine import Step
from benchmarks.experience import (
    Episode,
    ExperienceJournal,
    PromotionError,
    generalize,
    instantiate,
    promote,
    validate_skill,
)
from benchmarks.sandbox_tasks import Task


def ep(i: int, goal: str, steps: list[tuple[str, ...]], verified: bool = True) -> Episode:
    return Episode(
        id=f"e{i}",
        family="backup-edit",
        goal=goal,
        files=("a",),
        steps=tuple(Step(n + 1, op, tuple(a), ()) for n, (op, *a) in enumerate(steps)),
        verified=verified,
        model_calls=2,
        tokens=900,
    )


E1 = ep(
    1,
    "Back up config to prev before replacing config with off.",
    [("copy", "config", "prev"), ("write", "config", "off")],
)
E2 = ep(
    2,
    "Back up plan to old before replacing plan with Friday.",
    [("copy", "plan", "old"), ("write", "plan", "Friday")],
)
E3 = ep(
    3,
    "Back up note to bak before replacing note with done.",
    [("copy", "note", "bak"), ("write", "note", "done")],
)


def test_generalize_requires_two_verified_consistent_episodes() -> None:
    assert generalize([E1]) is None
    assert (
        generalize([E1, ep(9, E2.goal, [], True)._replace(steps=E2.steps, verified=False)]) is None
    )
    skill = generalize([E1, E2])
    assert skill is not None and skill.status == "candidate" and skill.version == 1
    assert skill.provenance == ("e1", "e2")


def test_generalize_refuses_when_procedures_differ() -> None:
    other = ep(
        4,
        "Back up plan to old before replacing plan with Friday.",
        [("copy", "plan", "old"), ("delete", "plan")],
    )
    assert generalize([E1, other]) is None


def test_generalize_refuses_values_not_grounded_in_goal() -> None:
    hidden = ep(
        5,
        "Back up plan to old before replacing plan with Friday.",
        [("copy", "plan", "old"), ("write", "plan", "Secret")],
    )
    assert generalize([E1, hidden]) is None


def test_instantiate_binds_parameters_and_rejects_nonmatching_goals() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    skill = skill._replace(status="approved")
    steps = instantiate(skill, "Back up cfg to cfg2 before replacing cfg with ready.", ("cfg",))
    assert steps is not None
    assert [s.action for s in steps] == [("copy", "cfg", "cfg2"), ("write", "cfg", "ready")]
    assert (
        instantiate(skill, "Back up cfg to cfg2 then delete cfg.", ("cfg",)) is None
    )  # misleading similarity
    assert (
        instantiate(skill, "Back up cfg to cfg2 before replacing cfg with ready.", ()) is None
    )  # precondition: source exists
    assert (
        instantiate(skill, "Back up cfg to cfg2 before replacing cfg with ready.", ("cfg", "cfg2"))
        is None
    )  # destination occupied


def test_parameter_values_are_validated() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    skill = skill._replace(status="approved")
    assert (
        instantiate(skill, "Back up ../../x to y before replacing ../../x with z.", ("../../x",))
        is None
    )
    long = "a" * 200
    assert (
        instantiate(skill, f"Back up {long} to y before replacing {long} with z.", (long,)) is None
    )


def good_tasks() -> list[Task]:
    return [
        Task(
            f"g{i}",
            f"Back up cfg{i} to c{i} before replacing cfg{i} with ready.",
            {f"cfg{i}": "v"},
            {f"cfg{i}": "ready", f"c{i}": "v"},
            (("copy", f"cfg{i}", f"c{i}"), ("write", f"cfg{i}")),
        )
        for i in range(3)
    ]


def test_candidate_is_quarantined_until_explicit_owner_promotion() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    with pytest.raises(PromotionError, match="evidence"):
        promote(skill, owner="alice")
    ev = validate_skill(skill, good_tasks())
    assert ev.passed == 3 and ev.total == 3
    approved = promote(skill._replace(evidence=ev), owner="alice")
    assert (
        approved.status == "approved" and approved.approved_by == "alice" and approved.version == 2
    )
    with pytest.raises(PromotionError, match="owner"):
        promote(skill._replace(evidence=ev), owner="")


def test_validation_failure_blocks_promotion() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    bad = Task(
        "t",
        "Back up cfg to cfg2 before replacing cfg with ready.",
        {"cfg": "v"},
        {"cfg": "WRONG"},
        (("copy", "cfg", "cfg2"), ("write", "cfg")),
    )
    ev = validate_skill(skill, [bad])
    assert ev.passed == 0
    with pytest.raises(PromotionError, match="evidence"):
        promote(skill._replace(evidence=ev), owner="alice")


def test_journal_is_local_append_only_and_roundtrips(tmp_path: Path) -> None:
    j = ExperienceJournal(tmp_path / "j.jsonl")
    j.append(E1)
    j.append(E2)
    assert [e.id for e in ExperienceJournal(tmp_path / "j.jsonl").all()] == ["e1", "e2"]


def test_evidence_is_bound_to_the_template_and_needs_three_tasks() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    ev = validate_skill(skill, good_tasks())
    tampered = skill._replace(template=(("delete", (("p", "p0"),)),), evidence=ev)
    with pytest.raises(PromotionError, match="evidence"):
        promote(tampered, owner="alice")
    small = validate_skill(skill, good_tasks()[:1])
    with pytest.raises(PromotionError, match="evidence"):
        promote(skill._replace(evidence=small), owner="alice")


def test_validation_tasks_must_be_disjoint_from_training_goals() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    train = Task(
        "tr",
        E1.goal,
        {"config": "v"},
        {"config": "off", "prev": "v"},
        (("copy", "config", "prev"), ("write", "config")),
    )
    with pytest.raises(PromotionError, match="disjoint"):
        validate_skill(skill, [train, *good_tasks()[:2]])


def test_candidate_skill_cannot_run_in_production() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    assert (
        instantiate(skill, "Back up cfg to cfg2 before replacing cfg with ready.", ("cfg",)) is None
    )


def test_skill_steps_outside_the_task_grant_are_not_validated_or_run() -> None:
    skill = generalize([E1, E2])
    assert skill is not None
    narrow = [
        Task(
            f"n{i}",
            f"Back up cfg{i} to c{i} before replacing cfg{i} with ready.",
            {f"cfg{i}": "v"},
            {f"cfg{i}": "ready", f"c{i}": "v"},
            (("write", f"cfg{i}"),),
        )  # copy not granted
        for i in range(3)
    ]
    assert validate_skill(skill, narrow).passed == 0


def test_goals_with_nul_or_excess_length_are_not_generalized(tmp_path: Path) -> None:
    nul = ep(
        7,
        "Back up a\x00b to old before replacing a\x00b with x.",
        [("copy", "a\x00b", "old"), ("write", "a\x00b", "x")],
    )
    assert generalize([E1, nul]) is None
    j = ExperienceJournal(tmp_path / "j.jsonl")
    j.path.write_text('{"goal": "a\\u0000b", "id": "x"}\n', encoding="utf8")
    with pytest.raises(ValueError):
        j.all()
