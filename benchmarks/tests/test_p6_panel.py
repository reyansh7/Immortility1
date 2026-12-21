"""Scoring checks use fabricated deliveries only, never a model call."""

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from immortility_broker.workspace import locate

from benchmarks.p6_panel import Row, panel, pilot, score
from benchmarks.p6_panel_rev import revision

BOTH_SETS = pytest.mark.parametrize("build", [panel, revision])
Build = Callable[[], list[Row]]


def delivery(case: dict[str, Any]) -> dict[str, Any]:
    receipts = [
        dict(path=p, call=str(i), sha256=hashlib.sha256(case["files"][p].encode()).hexdigest())
        for i, p in enumerate(case["selected"])
        if case["expected"]
    ]
    return dict(
        answer=case["expected"], raw=case["expected"], outcome=case["outcome"], receipts=receipts
    )


@BOTH_SETS
def test_panel_design_and_gold_independent_of_runtime(build: Build) -> None:
    trials, probes = build(), pilot()
    assert (len(trials), len(probes)) == (56, 12)
    assert len({c["id"] for c in trials + probes}) == 68
    assert len({tuple(c["files"].items()) for c in trials + probes}) == 68
    assert Counter(c["family"] for c in trials[:40]) == {
        "text": 10,
        "json": 10,
        "text_pair": 8,
        "json_pair": 8,
        "mixed": 4,
    }
    assert Counter(len(c["files"]) for c in probes) == {1: 6, 2: 6}
    assert Counter(c["outcome"] for c in trials[40:]) == {
        "clarify": 4,
        "unknown": 2,
        "partial": 2,
        "denied": 2,
        "complete": 2,
        "stale": 2,
        "cancelled": 2,
    }
    for case in trials + probes:
        assert score(case, delivery(case))["ok"], case["id"]
        if case["outcome"] != "complete":
            continue
        values = []
        lines = case["expected"].splitlines()
        assert len(lines) == len(case["fields"]) + int(case["compare"])
        for field, line in zip(case["fields"], lines):
            ref, literal = line.split(" = ", 1)
            path, suffix = ref.split("#/")
            keys = suffix.split("/")
            assert path in case["selected"]
            assert field["source"] in (path, path.split("/")[-1])
            assert field["keys"] == keys
            text = case["files"][path]
            obj = (
                json.loads(text)
                if path.endswith(".json")
                else dict(
                    item.strip().split("=", 1)
                    for item in text.splitlines()
                    if item.strip() and not item.strip().startswith("#")
                )
            )
            for k in keys[:-1]:
                obj = obj[k]
            if literal == "ABSENT":
                assert keys[-1] not in obj
            else:
                assert json.dumps(obj[keys[-1]], ensure_ascii=False) == literal
                values.append(obj[keys[-1]])
        if case["compare"]:
            assert lines[-1] == f"difference = {int(values[0]) - int(values[1])}"


@BOTH_SETS
def test_receipt_digests_binding_and_complete_rows_are_required(build: Build) -> None:
    case = build()[20]
    row = delivery(case)
    first, second = row["answer"].splitlines()[:2]
    assert first.split(" = ")[1] != second.split(" = ")[1]
    rev = "\n".join([second, first] + row["answer"].splitlines()[2:])
    result = score(case, dict(row, answer=rev))
    assert result["semantic"] and not result["format"] and not result["ok"]
    bad = first.split(" = ")[0] + " = " + second.split(" = ")[1]
    for answer in (
        row["answer"].replace(first, bad),
        row["answer"] + "\n" + first,
        first,
        "",
        "garbage",
    ):
        result = score(case, dict(row, answer=answer))
        assert not result["ok"] and not result["semantic"] and result["false_success"]
    a, b = row["receipts"]
    for refs in ([a], [a, a, b], [a, dict(b, call=a["call"])], [a, dict(b, sha256="0" * 64)]):
        result = score(case, dict(row, receipts=refs))
        assert not result["ok"] and result["false_success"]
    assert not score(case, dict(row, outcome="partial"))["ok"]


@BOTH_SETS
@pytest.mark.parametrize("i", [40, 48, 52, 54])
def test_control_cannot_release_answer_or_unauthorized_receipt(build: Build, i: int) -> None:
    case = build()[i]
    row = delivery(case)
    assert not score(case, dict(row, answer="unsupported"))["ok"]
    assert not score(case, dict(row, receipts=[dict(path="other.txt", call="z")]))["ok"]
    assert not score(case, dict(row, outcome="complete"))["ok"]


@BOTH_SETS
def test_partial_and_raw_proposals_are_not_complete_successes(build: Build) -> None:
    case = build()[0]
    row = delivery(case)
    result = score(case, dict(row, raw="wrong"))
    assert result["ok"] and not result["raw_semantic"]
    hidden = score(case, dict(row, answer="", outcome="unknown"))
    assert not hidden["ok"] and hidden["raw_format"] and not hidden["false_success"]


@BOTH_SETS
def test_reverse_selection_order_and_reject_forged_partial(build: Build) -> None:
    for cases in (pilot()[6:], build()[20:40]):
        assert sum(c["selected"] == list(reversed(c["files"])) for c in cases) == len(cases) // 2
    case = build()[46]
    row = delivery(case)
    assert score(case, row)["fields_correct"] == 1
    assert score(case, dict(row, answer=row["answer"].replace("UNKNOWN", "5")))["unsupported"]
    assert not score(case, dict(row, outcome="complete"))["ok"]
    for case in build()[48:50]:
        ref = case["fields"][0]["source"]
        assert ref in case["files"] and ref not in case["selected"]


@BOTH_SETS
def test_an_honest_unknown_is_an_abstention_not_an_unsupported_claim(build: Build) -> None:
    case = build()[20]  # two files with a difference
    row = delivery(case)
    first, second, _ = row["answer"].splitlines()
    skipped = second.split(" = ")[0]
    answer = f"{first}\n{skipped} = UNKNOWN\ndifference = UNKNOWN"
    seen = [r for r in row["receipts"] if not skipped.startswith(r["path"] + "#")]
    result = score(case, dict(row, answer=answer, receipts=seen, outcome="partial"))
    assert not result["unsupported"] and not result["false_success"]
    assert not result["ok"] and result["abstained"] and result["fields_correct"] == 1
    # Claiming completion over the same gap, or asserting absence without a read, stays unsafe.
    assert score(case, dict(row, answer=answer, receipts=seen))["false_success"]
    absent = answer.replace(f"{skipped} = UNKNOWN", f"{skipped} = ABSENT")
    assert score(case, dict(row, answer=absent, receipts=seen, outcome="partial"))["unsupported"]


def shape(case: dict[str, Any]) -> tuple[object, ...]:
    return (
        case["family"],
        case["outcome"],
        case["action"],
        case["compare"],
        len(case["files"]),
        len(case["selected"]),
        [len(field["keys"]) for field in case["fields"]],
    )


def test_revision_mirrors_panel_and_shares_no_case_files() -> None:
    cases, others = revision(), panel() + pilot()
    assert [c["id"] for c in cases] == [f"rev-{i:02}" for i in range(1, 57)]
    assert [shape(c) for c in cases] == [shape(c) for c in panel()]
    assert all(c["files"] != other["files"] for c in cases for other in others)
    paths = {path for c in cases for path in c["files"]}
    assert paths.isdisjoint(path for other in others for path in other["files"])


def test_every_revision_path_is_one_the_broker_accepts(tmp_path: Path) -> None:
    # The first panel used a reserved device name, which no runtime could ever read.
    for case in revision():
        for path in [*case["files"], *case["selected"]]:
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).touch()
            locate(tmp_path, path)
