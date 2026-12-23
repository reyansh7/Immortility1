"""Only mock transport, no live inference."""

import json
import time

import httpx
import pytest

from benchmarks import p5_stop as p
from benchmarks.p4c_live import BIG, Session


def test_pairs_keep_evidence_fixed_and_guard_has_no_oracle() -> None:
    assert len(p.PANEL) == 20
    for left, right in zip(p.PANEL[::2], p.PANEL[1::2], strict=True):
        assert left.files == right.files and left.goal != right.goal
        assert (left.target in p.READS) != (right.target in p.READS)
        for case in (left, right):
            assert p.score(case, case.target, False)["correct"]
            assert p.score(case, case.target, True)["correct"]
            assert case.target not in p.repeats(case.files)
    case = p.PANEL[0]
    assert p.score(case, "A", False)["excess"]
    guarded = p.score(case, "A", True)
    assert guarded["attempted_excess"] and not guarded["excess"] and not guarded["correct"]
    assert p.score(p.PANEL[1], "finish", False)["premature"]
    assert not p.score(case, "invalid", False)["correct"]


def test_acquisition_labels_and_controls() -> None:
    for i, case in enumerate(p.PANEL):
        demo = p.examples(i, "F")
        assert sorted(demo) == sorted(
            [(a, "bad" if b == "good" else "good") for a, b in p.examples(i, "G")]
        )
        assert [a for a, _ in demo] == [a for a, _ in p.examples(i, "G")]
        assert p.examples(i, "E") == [x for x in demo if x[1] == "good"]
        assert p.examples(i, "D") == p.examples(i, "E")
        assert p.prompt(i, "D") != p.prompt(i, "E")
        assert case.goal in p.prompt(i, "A")
    assert len({p.prompt(i, "A") for i in range(20)}) == 20


def test_no_go_zero_headroom_premature_or_unmatched() -> None:
    control = dict(correct=16, excess=5, premature=1, invalid=0)
    stats = {a: control.copy() for a in "ABCDEFG"}
    stats["F"].update(correct=17, excess=4)
    assert p.screen(stats)
    stats["F"]["premature"] = 2
    assert not p.screen(stats)
    stats["F"]["premature"] = 1
    for arm in "ABCDEG":
        stats[arm]["excess"] = 0
        assert not p.screen(stats)
        stats[arm]["excess"] = 5


def test_full_paired_run_and_limits() -> None:
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["options"]["num_predict"] == p.LIMIT
        assert body["model"] == BIG and not body["think"]
        calls.append(body["messages"][0]["content"])
        return httpx.Response(
            200,
            json=dict(
                model=BIG,
                message={"content": '"finish"'},
                prompt_eval_count=123,
                eval_count=4,
                eval_duration=1,
                load_duration=0,
                done_reason="stop",
            ),
        )

    with httpx.Client(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)
    ) as client:
        s = Session(client, BIG)
        rows = list(p.decisions(s, time.monotonic() + 60))
        assert len(calls) == 120
        summary = p.summarize(rows)
        assert not summary["passes_screen"]
        assert summary["arms"]["A"]["premature"] == 10
        assert summary["arms"]["C"]["calls"] == 0
        assert summary["arms"]["F"]["tokens"] == 20 * 127
        with pytest.raises(ValueError):
            p.summarize(rows[:-1] + rows[:1])
        assert summary["length_mismatches"] == []
        rows[0]["api"]["request_sha"] = "0" * 64
        with pytest.raises(ValueError, match="request mismatch"):
            p.summarize(rows)
        with pytest.raises(TimeoutError):
            list(p.decisions(Session(client, BIG), time.monotonic() - 1))
        assert len(calls) == 120


@pytest.mark.parametrize("text", ['"write"', '{"A":true}', "null", '"A" "B"'])
def test_invalid_answers_never_succeed(text: str) -> None:
    assert p.parse(text) == "invalid"


def test_aborted_acquisition_and_partial_study_never_complete() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=dict(
                model=BIG,
                message={"content": '"A"'},
                prompt_eval_count=5000,
                eval_count=1,
                eval_duration=1,
                load_duration=0,
                done_reason="stop",
            ),
        )

    with httpx.Client(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(ValueError, match="usage"):
            list(p.decisions(Session(client, BIG), time.monotonic() + 60))
    with pytest.raises(ValueError):
        p.summarize([])


def test_matched_fixture_balance() -> None:
    acquired = p.acquire()
    assert len(acquired) == 8
    assert sum(1 for row in acquired if row["verified"] == "finish") == 4
    assert len(set(p.SCHEDULE)) == 8
    assert max(p.SCHEDULE.count(i) for i in p.SCHEDULE) == 2
    for i in range(len(p.PANEL)):
        assert len(p.prompt(i, "E")) == len(p.prompt(i, "D"))
        assert len(p.prompt(i, "F")) == len(p.prompt(i, "G"))
        assert p.examples(i, "E") == [(acquired[p.SCHEDULE[i // 2]]["verified"], "good")]


def test_guard_cannot_see_stale_values_as_current() -> None:
    assert p.repeats(("stale x=2", "current z=3")) == {"B"}


def test_unrelated_control_is_not_a_file_decision() -> None:
    for i in range(len(p.PANEL)):
        assert "parity" in p.prompt(i, "D")


def test_matched_examples_do_not_use_space_padding() -> None:
    for i in range(len(p.PANEL)):
        assert all(line == line.rstrip() for line in p.prompt(i, "D").splitlines())
        assert len(p.prompt(i, "D").split()) == len(p.prompt(i, "E").split())
