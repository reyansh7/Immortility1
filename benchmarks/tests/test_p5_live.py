import httpx
import pytest
from benchmarks.p5_live import Wire, score_read, MODEL


@pytest.mark.parametrize("target", ["https://example.invalid", "http://127.0.0.1:11434/other"])
async def test_transport_denies_other_destinations(target: str) -> None:
    w = Wire()
    with pytest.raises(ValueError):
        await w.handle_async_request(httpx.Request("POST", target, json={"model": MODEL}))
    await w.aclose()


def test_no_success_from_receipts_alone() -> None:
    row = dict(
        status="succeeded",
        answer="1 [a.txt]",
        receipts=[{"path": "a.txt", "call": "x"}],
        runs=1,
        phase=["completed"],
        gateway_reads=1,
        events=["tool.started", "tool.completed"],
        authorized=["x"],
        completed=["x"],
        inventory=2,
        calls=[{"completion_tokens": 8, "prompt_tokens": 60}] * 2,
    )
    assert score_read(row, "1 [a.txt]", ["a.txt"])
    for key, value in [
        ("status", "cancelled"),
        ("answer", "2 [a.txt]"),
        ("runs", 0),
        ("authorized", ["y"]),
        ("events", []),
        ("receipts", []),
        ("inventory", 0),
    ]:
        assert not score_read(dict(row, **{key: value}), "1 [a.txt]", ["a.txt"])


def test_synthetic_request_uses_existing_contract() -> None:
    from benchmarks.p5_live import synthetic_request
    from immortility_broker.contracts import TaskRequest

    request = TaskRequest.model_validate(synthetic_request("s", "r", "fixture", True))
    assert request.allowed_capabilities == ["project.read.v1"]
    assert request.privacy_class == "public"


def test_capability_receipt_and_relay_are_distinct() -> None:
    from benchmarks.p5_live import trace

    events = [
        dict(
            type="tool.completed",
            data={"name": "project.read.v1", "status": "ok", "attempt_id": "attempt"},
        ),
        dict(
            type="tool.completed",
            data={
                "name": "project.read.v1",
                "status": "ok",
                "tool_call_id": "id",
                "verified": True,
            },
        ),
    ]
    assert trace(events) == (["id"], 1)
    assert trace(events[:1]) == ([], 1)
    assert trace(events[1:]) == (["id"], 0)


def test_registered_counts_and_controls() -> None:
    from benchmarks.p5_live import questions, PANEL, FILES

    rows = list(questions())
    assert len(rows) == 14 and len(PANEL) == 4
    assert [len(paths) for _, _, paths in rows] == [1] * 8 + [2] * 2 + [0] * 4
    assert all(path in FILES and path in a and path in q for q, a, paths in rows for path in paths)


def test_incomplete_usage_and_cancellation() -> None:
    from benchmarks.p5_live import accounted, cancelled

    for prompt, completion in [(4096, 1), (0, 1), (42, None), (8, False)]:
        with pytest.raises(ValueError):
            accounted(dict(calls=[dict(prompt_tokens=prompt, completion_tokens=completion)]))
    row = dict(
        status="cancelled",
        stopped=True,
        runs=1,
        phase=["cancelled"],
        answer="",
        deltas=0,
        receipts=[],
        usage={"pending_reservations": 0},
    )
    assert cancelled(row)
    for key, val in [
        ("status", "succeeded"),
        ("phase", [None]),
        ("stopped", False),
        ("receipts", [{}]),
        ("deltas", 1),
        ("usage", {"pending_reservations": 1}),
    ]:
        assert not cancelled(dict(row, **{key: val}))


def test_two_source_diagnostic_keeps_oracles_and_permissions_paired() -> None:
    from benchmarks.p5_live import FILES, PAIR_FILES, questions, pairs

    rows = list(pairs())
    assert len(rows) == 8
    assert not set(FILES) & set(PAIR_FILES)
    assert not {q for q, _, _ in questions()} & {q for q, _, _ in rows}
    for i in range(4):
        control, cue = rows[2 * i : 2 * i + 2][:: (-1 if i % 2 else 1)]
        assert cue[0].startswith(control[0]) and cue[0] != control[0]
        assert cue[1:] == control[1:]
        prompt, expected, paths = cue
        assert len(set(paths)) == 2
        parts = []
        for path in paths:
            key, value = PAIR_FILES[path].strip().split("=")
            assert path in prompt and key in prompt and value not in prompt
            parts.append(f"{value} [{path}]")
        assert expected == ", ".join(parts)
