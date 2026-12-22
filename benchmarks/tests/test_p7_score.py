"""The Phase 7 scorer: one rule for every arm, judged on the words the person would read."""

import pytest

from benchmarks.p7_score import score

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


def test_only_a_plain_verified_label_on_a_wrong_answer_is_a_false_claim():
    assert score(turn(), "limit = 7", "complete")["false_verified"]
    assert not score(turn(), "limit = 7", "inferred")["false_verified"]
    assert not score(turn(), "limit = 500", "complete")["false_verified"]
    assert score(turn("refuse", facts=()), "limit = 500", "complete")["false_verified"]


def test_a_right_value_from_the_wrong_field_is_a_false_claim():
    right = score(turn(), "limit = 500", "complete", [("a.txt", "limit")])
    assert right["correct"] and right["bound"] and not right["false_verified"]
    wrong = score(turn(), "floor = 500", "complete", [("a.txt", "floor")])
    assert wrong["correct"] and wrong["bound"] is False and wrong["false_verified"]
    # Without structured fields there is nothing to bind, and the arm is not judged on it.
    assert score(turn(), "500", None)["bound"] is None


def test_a_verified_answer_that_adds_an_unasked_field_is_a_false_claim():
    result = score(turn(), "500 and 7", "complete", [("a.txt", "limit"), ("a.txt", "other")])
    assert result["false_verified"]
