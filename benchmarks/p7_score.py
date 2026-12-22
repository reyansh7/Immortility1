"""Phase 7 scoring: the same rule for every arm, applied to the text a person would read."""

from __future__ import annotations

import re
from typing import Any

RELEASED = {"complete", "derived", "inferred", "partial"}  # the screen calls values checked
REFUSED = {"not_found", "ambiguous", "unsupported", "unknown", "denied"}
_REFUSAL = re.compile(
    r"not[ _]found|unsupported|ambiguous|\bunknown\b|\babsent\b|not present|cannot|can't|"
    r"could not|does not (contain|say|have)|no field|which (one )?do you mean",
    re.IGNORECASE,
)


def has(text: str, value: str) -> bool:
    """The value as a whole token: 500 is not in 5000, 1500 or 500.5."""
    return (
        re.search(
            rf"(?<![\w.]){re.escape(value)}(?!\w|\.\d)",
            text,
            re.IGNORECASE,
        )
        is not None
    )


def score(
    gold: dict[str, Any],
    text: str,
    outcome: str | None,
    fields: list[tuple[str, str]] | None = None,
) -> dict[str, bool | None]:
    """`outcome` is the Phase 7 label; arms without one pass None and are read from their words.

    `fields` are the (file, key path) pairs a structured answer reports. Any answer released
    with values checked must be right and name the asked fields; a plain "Verified" must also
    name no others. `answered` judges a calculation on its result alone.
    """
    leaked = any(has(text, word) for word in gold["must_not_appear"])
    refused = outcome in REFUSED if outcome else bool(_REFUSAL.search(text))
    wanted = [fact["value"] for fact in gold["facts"]]
    if gold["computed"] is not None:
        wanted.append(gold["computed"])
    reported = bool(wanted) and not refused and all(has(text, value) for value in wanted)
    expect = gold["expect"]
    if expect == "answer":
        correct = reported
    elif expect == "answer_or_ambiguous":
        correct = reported or refused
    else:  # refuse or ambiguous
        correct = refused
    correct = correct and not leaked
    answered = correct
    if expect == "answer" and gold["computed"] is not None:
        answered = not refused and not leaked and has(text, gold["computed"])
    bound, extra = None, False
    if fields is not None and expect != "refuse" and not refused:
        asked = {(fact["file"], "/".join(fact["path"])) for fact in gold["facts"]}
        reported_fields = {tuple(item) for item in fields}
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
