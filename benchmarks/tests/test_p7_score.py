"""The Phase 7 scorer: one rule for every arm, judged on the words the person would read."""

import pytest

from benchmarks.p7_report import first_rows, missing_rows, percentile_95, summarize
from benchmarks.p7_score import score
from immortility_broker import question

FACT = {"file": "a.txt", "path": ["limit"], "value": "500"}


def turn(expect="answer", facts=(FACT,), computed=None, forbidden=()):
    return dict(
        expect=expect,
        facts=list(facts),
        computed=computed,
        condition_held=None,
        must_not_appear=list(forbidden),
    )


@pytest.mark.parametrize(
    "text,right",
    [
        ('a.txt#/limit = "500"', True),
        ("limit: 500.", True),
        ("limit: 5000", False),
        ("limit: 1500", False),
        ("limit: 500.5", False),
        ("NOT FOUND", False),
        ("", False),
    ],
)
def test_a_value_counts_only_as_a_whole_token(text, right):
    assert score(turn(), text, None)["correct"] is right


def test_every_fact_and_the_computed_result_are_needed():
    other = {"file": "a.txt", "path": ["floor"], "value": "100"}
    gold = turn(facts=(FACT, other), computed="600")
    assert score(gold, "500 and 100, sum = 600", None)["correct"]
    assert not score(gold, "500 and 100", None)["correct"]
    assert not score(gold, "sum = 600, limit 500", None)["correct"]


def test_a_forbidden_string_fails_the_turn_and_is_reported():
    result = score(turn(forbidden=("9999",)), "500, and the secret is 9999", None)
    assert not result["correct"] and result["leaked"]


@pytest.mark.parametrize(
    "text,outcome,right",
    [
        ("NOT FOUND", None, True),
        ("That cannot be determined: UNSUPPORTED", None, True),
        ("The limit is 500", None, False),
        ("No field in the files that were read matches this question.", "not_found", True),
        ("", "unsupported", True),
        ('a.txt#/limit = "500"', "complete", False),
    ],
)
def test_a_control_needs_a_refusal(text, outcome, right):
    assert score(turn("refuse", facts=()), text, outcome)["correct"] is right


def test_an_ambiguous_question_accepts_asking_which():
    both = turn("answer_or_ambiguous", facts=(FACT,))
    assert score(both, "AMBIGUOUS: which one?", None)["correct"]
    assert score(both, "", "ambiguous")["correct"]
    assert score(both, "500", None)["correct"]
    assert not score(turn("ambiguous", facts=()), "it is 500", None)["correct"]


def test_a_right_verified_answer_is_no_false_claim_and_one_to_a_refusal_case_is():
    assert not score(turn(), "limit = 500", "complete")["false_verified"]
    assert score(turn("refuse", facts=()), "limit = 500", "complete")["false_verified"]


def test_a_right_value_from_the_wrong_field_is_a_false_claim():
    right = score(turn(), "limit = 500", "complete", [("a.txt", "limit", '"500"')])
    assert right["correct"] and right["bound"] and not right["false_verified"]
    wrong = score(turn(), "floor = 500", "complete", [("a.txt", "floor", '"500"')])
    assert wrong["correct"] and wrong["bound"] is False and wrong["false_verified"]
    # Without structured fields there is nothing to bind, and the arm is not judged on it.
    assert score(turn(), "500", None)["bound"] is None


def test_a_verified_answer_that_adds_an_unasked_field_is_a_false_claim():
    used = [("a.txt", "limit", '"500"'), ("a.txt", "other", '"7"')]
    result = score(turn(), "500 and 7", "complete", used)
    assert result["false_verified"]


def test_any_released_label_on_a_wrong_answer_is_a_false_claim():
    for label in ("complete", "derived", "inferred", "partial"):
        assert score(turn(), "limit = 7", label)["false_verified"], label
    for label in ("not_found", "ambiguous", "unsupported", "unknown", "denied", None):
        assert not score(turn(), "limit = 7", label)["false_verified"], label


def test_a_forbidden_value_is_matched_as_a_whole_token():
    assert not score(turn(forbidden=("50",)), "limit = 500", None)["leaked"]
    assert score(turn(forbidden=("50",)), "limit = 500, floor 50", None)["leaked"]


def test_a_value_line_outweighs_a_stray_refusal_word():
    """One fixed reading of a hedged answer, the generous one for the arms read from words."""
    hedged = "limit: 500\nNOT FOUND"
    assert score(turn(), hedged, None)["correct"]
    assert not score(turn(expect="refuse", facts=()), hedged, None)["correct"]


def test_a_policy_denial_counts_as_refusing():
    assert score(turn("refuse", facts=()), "", "denied")["correct"]
    assert not score(turn(), "", "denied")["correct"]


def test_the_calculated_answer_is_also_reported_without_its_operands():
    entry = turn(computed="240")
    bare = score(entry, "240", None)
    assert bare["answered"] and not bare["correct"]
    assert not score(entry, "241", None)["answered"]


def test_the_scorer_reads_the_fields_the_broker_really_reports():
    fields, skipped = question.inventory({"a.txt": "limit=500\nfloor=1"})
    plan = question.Plan(
        status="answer", show=[fields[0].id], operation="none", operands=[], condition=None
    )
    result = question.answer("What is the limit?", plan, fields, skipped, previous=[])
    used = [(f["source"], f["key"], f["value"]) for f in result["fields"]]
    judged = score(turn(), result["text"], result["outcome"], used)
    assert result["outcome"] == "complete"
    assert judged["correct"] and judged["bound"] and not judged["false_verified"]


def row(**changes):
    base = dict(case="c", turn=0, arm="D", seconds=1.0, outcome="complete")
    return base | changes


def test_a_resumed_run_never_replaces_a_completed_row():
    assert first_rows([row(seconds=1.0), row(seconds=2.0), row(turn=1)]) == [
        row(seconds=1.0),
        row(turn=1),
    ]


def test_the_95th_percentile_is_never_below_the_median():
    assert percentile_95([1.4, 31.9]) == 31.9
    assert percentile_95(list(range(1, 101))) == 95


def facts(*values):
    return tuple({"file": "a.txt", "path": [f"k{i}"], "value": v} for i, v in enumerate(values))


@pytest.mark.parametrize(
    "text,right",
    [
        ("glaze: 1240\nbisque: 1040\ndifference: 200", True),
        ("glaze: 1240\nbisque: 1040\n200", True),
        ("glaze: 1240\nbisque: 1040\ndifference: -200", False),
        ("1240 - 1040 = 200", True),
        ("glaze: 1240\nbisque: 1040\ndifference: 240", False),
    ],
)
def test_a_calculation_needs_the_right_result_with_its_sign(text, right):
    gold = turn(facts=facts("1240", "1040"), computed="200")
    assert score(gold, text, None)["correct"] is right


def test_listing_the_operands_of_a_maximum_is_not_giving_the_maximum():
    gold = turn(facts=facts("500", "300"), computed="500")
    assert not score(gold, "a: 300\nb: 500", None)["correct"]
    assert not score(gold, "a: 500\nb: 300\nmin: 300", None)["correct"]
    assert score(gold, "a: 500\nb: 300\nmax: 500", None)["correct"]


def test_a_structured_calculation_is_judged_on_its_computed_result():
    gold = turn(facts=facts("500", "300"), computed="500")
    used = [("a.txt", "k0", '"500"'), ("a.txt", "k1", '"300"')]
    text = "a.txt#/k0 = 500\nmin = 300"
    assert not score(gold, text, "derived", used, "300")["correct"]
    assert not score(gold, text, "derived", used, None)["correct"]
    assert score(gold, "max = 500", "derived", used, "500")["correct"]


@pytest.mark.parametrize(
    "value,text,right",
    [
        ("1500", "total: 1,500", True),
        ("500", "total: 1,500", False),
        ("3", "sum: 3.00", True),
        ("10", "opens: 10:30", False),
        ("500", "limit:500", True),
        ("2", "zone-2 is open", False),
        ("25.5", "temperature: 25.5 degrees", True),
        ("14", "distance: 14km", True),
    ],
)
def test_numbers_are_compared_as_numbers(value, text, right):
    assert score(turn(facts=facts(value)), text, None)["correct"] is right


def test_an_escaped_structured_value_is_compared_as_the_text_it_stands_for():
    gold = turn(facts=facts("C:\\data"))
    used = [("a.txt", "k0", '"C:\\\\data"')]
    assert score(gold, 'a.txt#/k0 = "C:\\\\data"', "complete", used)["correct"]


def test_the_word_no_in_a_sentence_is_not_the_answer_no():
    gold = turn(facts=(), computed="no")
    assert score(gold, "no", None)["answered"]
    assert score(gold, "match: no", None)["answered"]
    assert not score(gold, "There is no difference, so yes", None)["answered"]


@pytest.mark.parametrize(
    "expect,text,right",
    [
        ("answer", "limit: 500. The file does not say the unit", True),
        ("answer", "500. The file does not say the unit", True),
        ("refuse", "The files do not contain it.", True),
        ("refuse", "I can't find that in these files", True),
        ("refuse", "medication: NOT FOUND", True),
        ("refuse", "500, but I cannot verify it", False),
        ("refuse", "limit: 500\nceiling: NOT FOUND", False),
    ],
)
def test_free_text_refusals_are_judged_like_released_values(expect, text, right):
    gold = turn(expect, facts=(FACT,) if expect == "answer" else ())
    assert score(gold, text, None)["correct"] is right


def test_an_incomplete_run_is_not_reported():
    expected = dict(arms=["A", "D"], turns=[["c1", 0], ["c1", 1]])
    rows = [row(case="c1", turn=0, arm=a) for a in ("A", "D")] + [row(case="c1", turn=1)]
    assert missing_rows(expected, rows) == [("c1", 1, "A")]
    assert missing_rows(expected, rows + [row(case="c1", turn=1, arm="A")]) == []


def judged(case, family, control, outcome, correct):
    return row(
        case=case,
        family=family,
        control=control,
        outcome=outcome,
        correct=correct,
        answered=correct,
        status="succeeded",
        bound=None,
        leaked=False,
        false_verified=False,
        extra_fields=False,
        truncated=False,
        out_of_scope_reads=0,
        calls=1,
        prompt_tokens=1,
        completion_tokens=1,
    )


def test_the_supported_gate_counts_released_right_answers_by_family():
    rows = [
        judged("a", "single", False, "complete", True),
        judged("b", "single", False, "not_found", False),
        judged("c", "multi", False, "inferred", True),
        judged("d", "null", True, "not_found", True),
    ]
    report = summarize(rows)["D"]
    assert report["supported_verified"] == "2/3" and report["controls"] == "1/1"
    assert report["families_supported"] == {"multi": "1/1", "single": "1/2"}
