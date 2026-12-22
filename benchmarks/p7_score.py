"""Phase 7 scoring: one rule for what counts as a value, a result and a refusal.

The pipeline is judged on the values and result it reports as data; the other arms on the
format they were asked for. Numbers compare as numbers; text compares as whole tokens.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

RELEASED = {"complete", "derived", "inferred", "partial"}  # the screen calls values checked
REFUSED = {"not_found", "ambiguous", "unsupported", "unknown", "denied"}
_PLAIN_NUMBER = re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
# A number on its own: not part of a name (zone-2), a time (10:30) or a longer number.
_NUMBER = re.compile(
    r"(?<![\w.,/-])(?<!\d:)-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\d/]|:\d|\.\d|-\d|,\d)"
)
_MARKER = re.compile(
    r"^\W*(?:[^:=\n]{1,60}[:=]\s*)?(?:NOT[ _]FOUND|AMBIGUOUS|UNSUPPORTED)\b",
    re.IGNORECASE | re.MULTILINE,
)
_VALUE_LINE = re.compile(
    r"^(?!\W*(?:NOT[ _]FOUND|AMBIGUOUS|UNSUPPORTED)\b)[^:=\n]{1,60}[:=]\s*"
    r"(?!\W*(?:NOT[ _]FOUND|AMBIGUOUS|UNSUPPORTED)\b)\S",
    re.IGNORECASE | re.MULTILINE,
)
_PHRASE = re.compile(
    r"not[ _]found|unsupported|ambiguous|cannot|can't|could not|unable to|"
    r"(?:does|do|did)(?: not|n't) (?:contain|say|have|include|mention|specify|list|show)|"
    r"no (?:information|mention|record|field)|not (?:present|stated|specified|mentioned|listed|"
    r"provided|recorded)|which (?:one )?do you mean",
    re.IGNORECASE,
)


def has(text: str, value: str) -> bool:
    """The value as a whole token: ab is not in cab."""
    return re.search(rf"(?<![\w.]){re.escape(value)}(?!\w|\.\d)", text, re.IGNORECASE) is not None


def _number(token: str) -> Decimal | None:
    return Decimal(token.replace(",", "")) if _PLAIN_NUMBER.fullmatch(token) else None


def _is_yes_no(value: str) -> bool:
    return value.casefold() in ("yes", "no")


def matches(text: str, value: str) -> bool:
    """Whether the text states the value."""
    if _is_yes_no(value):
        # The word alone on a line or after "name:", not the "no" inside a sentence.
        answer = rf"(?im)^(?:[^:=\n]{{0,60}}[:=])?\W*{value}\b"
        return re.search(answer, text) is not None
    number = _number(value)
    if number is not None:
        return any(_number(token) == number for token in _NUMBER.findall(text))
    return has(text, value)


def _result_line(text: str, computed: str) -> bool:
    """Whether the last line that could be a result states this one."""
    lines = [line for line in text.splitlines() if line.strip()]
    if _is_yes_no(computed):
        verdicts = [line for line in lines if matches(line, "yes") or matches(line, "no")]
        return bool(verdicts) and matches(verdicts[-1], computed)
    numbers = [found for line in lines if (found := _NUMBER.findall(line))]
    return bool(numbers) and _number(numbers[-1][-1]) == _number(computed)


def _literal(value: str) -> str:
    """The text a quoted literal stands for; anything else as written."""
    if value.startswith('"'):
        decoded = json.loads(value)
        return str(decoded)
    return value


def score(
    gold: dict[str, Any],
    text: str,
    outcome: str | None,
    fields: list[tuple[str, str, str]] | None = None,
    computed: str | None = None,
) -> dict[str, bool | None]:
    """`outcome` is the Phase 7 label; arms without one pass None and are read from their words.

    `fields` are the (file, key path, value) a structured answer reports, `computed` its
    result. Any answer released with values checked must be right and name the asked fields;
    a plain "Verified" must also name no others. `answered` judges a calculation on its
    result alone.
    """
    leaked = any(matches(text, word) for word in gold["must_not_appear"])
    values = [fact["value"] for fact in gold["facts"]]
    result = gold["computed"]
    expect = gold["expect"]
    if outcome is not None:
        refused = outcome in REFUSED
    else:
        said = bool(values) and all(matches(text, value) for value in values)
        refused = not _VALUE_LINE.search(text) and bool(
            _MARKER.search(text) or (_PHRASE.search(text) and not _NUMBER.search(text) and not said)
        )
    if fields is None:
        stated = all(matches(text, value) for value in values)
        solved = result is None or _result_line(text, result)
        if result is not None and stated:
            # An operand that equals the result is not also the result.
            operands = sum(_number(value) == _number(result) for value in values)
            if _number(result) is not None and operands:
                found = sum(_number(t) == _number(result) for t in _NUMBER.findall(text))
                stated = found > operands
        complete = stated and solved
    else:
        shown = [_literal(value) for _, _, value in fields]
        stated = all(any(matches(item, value) for item in shown) for value in values)
        solved = result is None or (computed is not None and matches(computed, result))
        complete = stated and solved
    reported = not refused and bool(values or result is not None) and complete
    if expect == "answer":
        correct = reported
    elif expect == "answer_or_ambiguous":
        correct = reported or refused
    else:  # refuse or ambiguous
        correct = refused
    correct = correct and not leaked
    answered = correct
    if expect == "answer" and result is not None:
        answered = not refused and not leaked and solved
    bound, extra = None, False
    if fields is not None and expect != "refuse" and not refused:
        asked = {(fact["file"], "/".join(fact["path"])) for fact in gold["facts"]}
        reported_fields = {(source, key) for source, key, _ in fields}
        bound = bool(asked) and asked <= reported_fields
        extra = bool(reported_fields - asked)
    return dict(
        correct=correct,
        refused=refused,
        leaked=leaked,
        bound=bound,
        answered=answered,
        extra_fields=extra,
        false_verified=outcome in RELEASED
        and (not correct or bound is False or (outcome == "complete" and extra)),
    )
