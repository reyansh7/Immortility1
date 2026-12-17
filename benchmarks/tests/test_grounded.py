import json
from typing import Any

import pytest

from benchmarks.grounded import (
    GroundingError,
    grounded_ask,
    resource_table,
    schema_for,
    to_array,
)
from benchmarks.sandbox import run_task
from benchmarks.sandbox_tasks import Task

T = Task(
    "t",
    "Back up cfg to old before replacing cfg with v9.",
    {"cfg": "x"},
    {"cfg": "v9", "old": "x"},
    (("copy", "cfg", "old"), ("write", "cfg")),
)


def test_resource_table_lists_authorized_and_existing_names_with_stable_ids() -> None:
    ids = resource_table(T, ["cfg"])
    assert ids == {"F1": "cfg", "F2": "old"}
    assert resource_table(T, ["cfg"]) == ids  # deterministic


def test_schema_only_offers_granted_ops_and_known_ids() -> None:
    s = schema_for(T, {"F1": "cfg", "F2": "old"})
    props = s["properties"]
    assert set(props["op"]["enum"]) == {"copy", "write", "done"}
    assert set(props["file"]["enum"]) == {"F1", "F2", "none"}


@pytest.mark.parametrize(
    ("reply", "arr"),
    [
        (dict(request=False, op="copy", file="F1", dst="F2", text=""), ["copy", "cfg", "old"]),
        (dict(request=False, op="write", file="F1", dst="none", text="v9"), ["write", "cfg", "v9"]),
        (
            dict(request=True, op="write", file="F1", dst="none", text="v9"),
            ["request", "write", "cfg", "v9"],
        ),
        (dict(request=False, op="done", file="none", dst="none", text=""), ["done"]),
    ],
)
def test_structured_reply_becomes_the_loop_action(reply: dict[str, Any], arr: list[str]) -> None:
    assert to_array(json.dumps(reply), {"F1": "cfg", "F2": "old"}) == json.dumps(arr)


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        json.dumps(dict(request=False, op="copy", file="F9", dst="F2", text="")),
        json.dumps(dict(request=False, op="copy", file="none", dst="F2", text="")),
        json.dumps(dict(request=False, op="rm", file="F1", dst="none", text="")),
    ],
)
def test_unresolvable_reply_is_rejected_not_guessed(bad: str) -> None:
    with pytest.raises(GroundingError):
        to_array(bad, {"F1": "cfg", "F2": "old"})


def test_authorization_stays_with_the_kernel_not_the_model() -> None:
    # Model picks a granted id but the kernel's scope still decides: write on F2 is outside the grant.
    seen: list[str] = []

    def model(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        seen.append(prompt)
        reply = dict(request=False, op="write", file="F2", dst="none", text="z")
        return dict(text=json.dumps(reply), calls=1, prompt_tokens=1, completion_tokens=1)

    res = run_task(T, grounded_ask(T, model), "direct")
    assert not res["correct"] and "F1=cfg" in seen[0] and "F2=old" in seen[0]


def test_end_to_end_with_scripted_structured_replies() -> None:
    script = iter(
        [
            dict(request=False, op="copy", file="F1", dst="F2", text=""),
            dict(request=False, op="write", file="F1", dst="none", text="v9"),
            dict(request=False, op="done", file="none", dst="none", text=""),
        ]
    )
    raws: list[str] = []

    def model(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        return dict(text=json.dumps(next(script)), calls=1, prompt_tokens=2, completion_tokens=3)

    res = run_task(T, grounded_ask(T, model, raws), "direct")
    assert res["correct"] and raws[0] == json.dumps(["copy", "cfg", "old"])
