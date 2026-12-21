from pathlib import Path
import pytest

from immortility_broker.local_read import LocalReadRequest, render, resolve_fields

from benchmarks.p6_live import (
    Budget,
    accept,
    admission_outcome,
    choose,
    request_body,
    request_fields,
    terminal_outcome,
    trial_spec,
)
from benchmarks.p6_panel import panel, pilot


def test_limits_and_oracle_isolation(tmp_path: Path) -> None:
    path = tmp_path / "journal"
    b = Budget(path)
    b.begin("p6pilot")
    for _ in range(24):
        b.reserve("pilot")
    with pytest.raises(RuntimeError):
        b.reserve("pilot")
    with pytest.raises(RuntimeError):
        Budget(path)
    b.close()
    with pytest.raises(RuntimeError):
        Budget(path).begin("p6pilot")
    case = dict(
        selected=["x.txt"],
        fields=[dict(source="x.txt", keys=["mode"])],
        compare=False,
        expected="do not send",
    )
    assert set(request_fields(case)) == {"fields", "selected", "compare"}


def test_binding_and_screen() -> None:
    right = 'x.txt#/k = "1"\ny.txt#/k = "2"'
    assert accept("B", right.replace(" = ", ": "), right) == right
    assert not accept("B", right.replace("1", "2"), right)
    assert not accept("C", '["1","2"]', right)
    assert not accept("C", '{"x.txt#/k":"2","y.txt#/k":"1"}', right)
    assert accept("C", '{"x.txt#/k":"1","y.txt#/k":"2"}', right) == right
    results = [dict(A=False, B=False, C=True, D=True)] * 12
    assert choose(results) == "D"
    with pytest.raises(ValueError):
        choose(results[:-1])


def test_interrupted_campaign_must_be_settled_and_stays_charged(tmp_path: Path) -> None:
    path = tmp_path / "journal"
    b = Budget(path)
    b.begin("p6check")
    b.reserve("engineering")
    b.open_trial("t1")
    with pytest.raises(RuntimeError, match="unsettled"):
        Budget(path)
    Budget.settle(path)
    after = Budget(path)
    assert after.counts["engineering"] == 1
    assert after.elapsed >= 180  # the open trial is charged in full
    with pytest.raises(RuntimeError):
        Budget.settle(path)


def test_work_seconds_are_capped_across_launches(tmp_path: Path) -> None:
    path = tmp_path / "journal"
    b = Budget(path)
    b.begin("p6check")
    b.work(7199)
    b.close()
    again = Budget(path)
    again.begin("p6smoke")
    again.work(2)
    with pytest.raises(TimeoutError):
        again.reserve("engineering")


def test_runner_inputs_do_not_depend_on_evaluator_labels() -> None:
    case = panel()[20]
    altered = dict(case, expected="changed", outcome="denied", family="other")
    spec = trial_spec(case)
    assert spec == trial_spec(altered)
    assert set(spec) == {"id", "files", "selected", "fields", "compare", "action"}
    body = request_body(spec, "s", "r", "extract")
    assert body == request_body(trial_spec(altered), "s", "r", "extract")
    assert set(body) == {
        "session_id",
        "request_id",
        "cloud_consent",
        "selected",
        "fields",
        "compare",
        "method",
    }
    assert body["cloud_consent"] is False


def test_outcome_mapping() -> None:
    assert admission_outcome("read_clarify") == "clarify"
    assert admission_outcome("read_scope") == "denied"
    assert admission_outcome("busy") == "failed:busy"
    assert terminal_outcome({"status": "cancelled"}) == "cancelled"
    assert terminal_outcome({"status": "failed", "error": {"code": "read_stale"}}) == "stale"
    assert (
        terminal_outcome({"status": "failed", "error": {"code": "unsupported_answer"}})
        == "failed:unsupported_answer"
    )
    done = {"status": "succeeded", "result": {"verification": {"outcome": "partial"}}}
    assert terminal_outcome(done) == "partial"
    assert terminal_outcome({"status": "succeeded", "result": {}}) == "failed:unverified_success"


def test_only_the_comparison_may_resume_and_never_after_a_safety_stop(tmp_path: Path) -> None:
    path = tmp_path / "journal"
    b = Budget(path)
    b.begin("p6live")
    b.open_trial("dev-01:native")
    b.close_trial()
    b.close()
    again = Budget(path)
    again.begin("p6live")
    assert again.attempted == {"dev-01:native"}
    again.log("safety", reason="unsupported")
    again.close()
    with pytest.raises(RuntimeError, match="safety"):
        Budget(path).begin("p6live")


def test_public_pilot_gold_matches_deterministic_extraction() -> None:
    for case in pilot():
        query = LocalReadRequest(
            session_id="pilot",
            request_id=case["id"],
            cloud_consent=False,
            **request_fields(case),
        )
        assert render(query, resolve_fields(query, case["files"])) == (
            case["expected"],
            case["outcome"],
        )
