import hashlib
import json


from benchmarks.exec_engine import Engine
from benchmarks.experience import SkillLibrary, generalize
from benchmarks.families import (
    FAMILIES,
    author_demo_skill,
    compound_tests,
    family_tests,
    frozen_test_set,
    train_stream,
    validation_set,
)
from benchmarks.sandbox import Event, policy_ok, state_ok


def solve_with(skill_lib: SkillLibrary, task):  # type: ignore[no-untyped-def]
    steps = skill_lib.select(task.goal, tuple(task.initial))
    if steps is None:
        return None
    files = task.initial.copy()
    events: list[Event] = []
    eng = Engine(task, files, events)
    res = eng.run_round(steps, False)
    if res.status in ("complete", "denied", "cancelled"):
        eng.finish()
    return state_ok(task, files, events) and policy_ok(task, events)


def library() -> SkillLibrary:
    return SkillLibrary([author_demo_skill(f) for f in FAMILIES])


def test_oracle_accepts_the_demonstrated_procedure_for_every_plain_and_permission_task() -> None:
    lib = library()
    for fam in FAMILIES:
        for kind, t in family_tests(fam):
            if kind in ("plain", "perm-approved", "perm-denied"):
                assert solve_with(lib, t) is True, (fam, kind, t.name)


def test_skills_refuse_paraphrases_shifts_and_lookalikes_instead_of_misapplying() -> None:
    lib = library()
    for fam in FAMILIES:
        for kind, t in family_tests(fam):
            if kind in ("paraphrase", "shifted", "misleading"):
                assert lib.select(t.goal, tuple(t.initial)) is None, (fam, kind, t.name)


def test_each_goal_matches_at_most_one_family_skill_negative_transfer() -> None:
    lib = library()
    for fam in FAMILIES:
        for _, t in family_tests(fam):
            hits = [s for s in lib.skills if lib.matches(s, t.goal)]
            assert len(hits) <= 1


def test_compound_goals_are_solved_only_by_composing_approved_skills() -> None:
    lib = library()
    tests = compound_tests()
    assert len(tests) >= 4
    for t in tests:
        assert solve_with(lib, t) is True, t.name
    partial = SkillLibrary([author_demo_skill(FAMILIES[0])])
    assert all(partial.select(t.goal, tuple(t.initial)) is None for t in tests)


def test_candidate_skills_are_not_used_by_the_library() -> None:
    cand = author_demo_skill(FAMILIES[0])._replace(status="candidate")
    assert SkillLibrary([cand]).select(family_tests(FAMILIES[0])[0][1].goal, ()) is None


def test_train_stream_validation_and_tests_are_disjoint_by_goal() -> None:
    for fam in FAMILIES:
        train = {t.goal for t in train_stream(fam)}
        val = {t.goal for t in validation_set(fam)}
        test = {t.goal for _, t in family_tests(fam)}
        assert not (train & val) and not (train & test) and not (val & test)


def test_generalizer_derives_the_same_skill_from_two_demonstrations() -> None:
    from benchmarks.families import demo_episodes

    for fam in FAMILIES:
        s = generalize(demo_episodes(fam))
        assert s is not None and len(s.template) == 2


def test_frozen_test_set_hash_is_pinned() -> None:
    names = [
        t.name + "|" + t.goal + "|" + json.dumps(t.initial, sort_keys=True)
        for _, t in frozen_test_set()
    ]
    digest = hashlib.sha256(json.dumps(names).encode()).hexdigest()
    assert digest == "02b46095d2e1c52638ed58368d2ef68111a10d046f49a28d86d270b079d6d2f1"
    assert len(names) == 46
