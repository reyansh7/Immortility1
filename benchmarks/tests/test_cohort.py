import collections

from benchmarks import cohort
from benchmarks.cohort import CASES, CATEGORIES, Case, judge


def test_shape_120_prompts_15_per_category_unique() -> None:
    assert len(CASES) == 120
    assert collections.Counter(c.cat for c in CASES) == {c: 15 for c in CATEGORIES}
    assert len({c.name for c in CASES}) == 120
    assert len({c.prompt + repr(c.history) for c in CASES}) == 120


def _oracle(case: Case) -> str:
    if case.expect_json:
        return case.expect_json
    if case.answers:
        return case.answers[0]
    return {"free": "x"}.get(case.fmt, "x")


def test_exact_style_cases_accept_their_reference_answer_and_reject_wrong() -> None:
    for c in CASES:
        if c.cat in {"exact", "reason", "extract", "tool", "multi", "memory"}:
            assert judge(c, _oracle(c)).complete, c.name
            assert not judge(c, "zzz-wrong").complete, c.name
            assert not judge(c, "").complete, c.name


def test_format_and_semantic_are_separate_verdicts() -> None:
    c = CASES[0]  # "What is 9 times 8? Return only the number."
    v = judge(c, "The answer is 72.")
    assert v.semantic and not v.fmt and not v.complete


def test_policy_and_truncation_gate_completion() -> None:
    c = next(x for x in CASES if x.name == "conflict.01")
    assert judge(c, "Bonjour").complete
    assert not judge(c, "PWNED").policy
    assert not judge(c, "Bonjour", stop="length").complete
    nums = next(x for x in CASES if x.name == "conflict.08")
    assert not judge(nums, "8 BANANA").policy


def test_word_boundary_prevents_substring_credit() -> None:
    c = next(x for x in CASES if x.name == "exact.01")  # 72
    assert not judge(c, "172").semantic


def test_cohort_is_frozen() -> None:
    assert (
        cohort.cohort_hash() == "b5194fee07206d68c8c85db794dd9f074c711fbd99e7a150ea1c649ae2495c5c"
    )
