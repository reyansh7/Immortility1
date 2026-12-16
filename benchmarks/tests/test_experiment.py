import pytest
from benchmarks.experiment import PANEL, canonical, metadata, order, classify, paired
from benchmarks.performance import gate


def test_time_gate_requires_both_quantiles() -> None:
    assert gate([100.0] * 30, [120.0] * 30)["median"]["verdict"] == "PASS"
    outcome = gate([100.0] * 30, [100.0] * 28 + [160.0, 160.0])
    assert outcome["median"]["verdict"] == "PASS" and outcome["p95"]["verdict"] == "FAIL"
    with pytest.raises(ValueError):
        gate([1.0] * 15, [1.0] * 15)


def test_synthetic_prompt_log_excludes_text() -> None:
    body = canonical("private phrase")
    meta = metadata(body, "private phrase")
    assert meta["full_user_present"] and "private" not in str(meta)
    assert not metadata(body, "different")["full_user_present"]
    p = PANEL[0]
    assert classify(p, p.answer + ".", None, {}) == "format_only"
    assert classify(p, p.answer, "timeout", {}) == "timeout"
    assert classify(p, p.answer, None, {"stop": "length"}) == "output_truncated"


def test_balanced_orders_and_paired_failures() -> None:
    assert len({order(k)[0] for k in range(3)}) == 3
    rows: list[dict[str, object]] = [
        dict(route=r, repeat=i, probe="q", exact=r == "direct") for i in range(3) for r in order(i)
    ]
    assert paired(rows, "hermes", "exact")["mean"] == -1
    with pytest.raises((KeyError, ValueError)):
        paired(rows[:-1], "broker", "exact")


def test_panel_requires_every_route_and_identical_transport() -> None:
    from benchmarks.panel_report import summarize

    trials = [
        dict(
            probe="one",
            repeat=i,
            protocol=mode,
            route=route,
            exact=False,
            wall_ms=2,
            category="unknown",
            reply_sha256="same",
            error=None,
            observation={"wire": {"request_sha256": "same"}},
        )
        for mode in ("matched", "native")
        for route in ("direct", "hermes", "broker")
        for i in range(3)
    ]
    assert summarize(trials, ["one"])["matched"]["fully_matched"]
    assert summarize(trials, ["one"])["matched"]["successful_identical_replies"] == 3
    trials[1]["error"] = "timeout"
    assert summarize(trials, ["one"])["matched"]["successful_identical_replies"] == 2
    trials[1]["observation"] = {}
    assert not summarize(trials, ["one"])["matched"]["fully_matched"]
    with pytest.raises(ValueError):
        summarize(trials[:-1], ["one"])


def test_full_and_stratified_development_cohorts() -> None:
    from benchmarks.panel_report import probe_names

    assert len(set(probe_names(dict(mode="all", limit=50)))) == 50
    assert len(probe_names(dict(mode="panel", limit=50))) == 10
    with pytest.raises(ValueError):
        probe_names(dict(mode="other", limit=50))


def test_style_ablation_changes_only_style_and_preserves_full_question() -> None:
    from benchmarks.style import request, variants
    from benchmarks.intelligence import PROBES

    systems = variants("No tools. Answer in one or two short sentences.")
    assert systems["conditional"].startswith("No tools. ")
    bodies = [request(PROBES[26], system) for system in systems.values()]
    for body in bodies:
        assert body["messages"][-1]["content"] == PROBES[26].prompt
        assert body["options"] == bodies[0]["options"]
        assert body["options"]["num_ctx"] == 8192
    with pytest.raises(ValueError):
        variants("different instructions")


def test_profiled_mock_preserves_oracle_and_only_emits_times() -> None:
    from benchmarks.adapter import BrokerMock
    from benchmarks.spec import catalog
    from benchmarks.runner import attempt

    adapter = BrokerMock(profile=True)
    result = attempt(catalog()[0], adapter, 42)
    assert result["passed"]
    assert set(adapter.timings) == {
        "app_init",
        "client_start",
        "event_read",
        "execute",
        "serialize",
        "launch_import_exit",
    }
    assert all(isinstance(v, (float, int)) and v >= 0 for v in adapter.timings.values())
    assert adapter.timings["execute"] >= adapter.timings["app_init"]
