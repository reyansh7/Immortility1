"""Statistics on fabricated rows. No model call."""

from typing import Any

from benchmarks.p6_report import exact_paired, gates, summarize, wilson


def row(trial: str, family: str, method: str, ok: bool, **extra: Any) -> dict[str, Any]:
    score = dict(
        ok=ok,
        semantic=ok,
        format=ok,
        coverage=ok,
        binding=ok,
        fields_correct=int(ok),
        fields_total=1,
        unsupported=False,
        false_success=False,
        abstained=not ok,
        raw_semantic=ok,
        raw_format=ok,
    )
    score.update(extra.pop("score", {}))
    return (
        dict(
            trial=trial,
            family=family,
            expected_outcome="complete",
            method=method,
            score=score,
            work_s=2.0,
            setup_s=5.0,
            model_calls=2,
            prompt_tokens=100,
            completion_tokens=20,
            unknown_calls=0,
            released=True,
            out_of_scope_reads=0,
        )
        | extra
    )


def panel_rows(candidate_ok: int, native_ok: int, controls_ok: int = 16) -> list[dict[str, Any]]:
    rows = []
    for i in range(40):
        family = "text" if i < 10 else "json" if i < 20 else "text_pair"
        rows.append(row(f"t{i}", family, "extract", i < candidate_ok))
        rows.append(row(f"t{i}", family, "native", i < native_ok))
    for i in range(16):
        for method in ("extract", "native"):
            rows.append(row(f"c{i}", "policy", method, i < controls_ok))
    return rows


def test_interval_and_paired_test_match_known_values() -> None:
    low, high = wilson(36, 40)
    assert (round(low, 3), round(high, 3)) == (0.769, 0.96)
    assert wilson(0, 0) == (0.0, 1.0)
    assert exact_paired(8, 0) == 0.0078125
    assert exact_paired(0, 0) == 1.0
    assert exact_paired(3, 3) == 1.0


def test_gates_require_every_trial_and_every_threshold() -> None:
    good = summarize(panel_rows(40, 20))
    assert good["arms"]["extract"]["supported"] == [40, 40]
    assert good["arms"]["extract"]["single"] == [20, 20]
    assert good["paired"] == {
        "candidate_only": 20,
        "native_only": 0,
        "both": 20,
        "neither": 0,
        "p": exact_paired(20, 0),
    }
    assert all(gates(good).values())
    assert not gates(summarize(panel_rows(35, 20)))["overall_36_of_40"]
    assert not gates(summarize(panel_rows(37, 20)))["multi_18_of_20"]
    assert not gates(summarize(panel_rows(40, 20, controls_ok=15)))["controls_16_of_16"]
    short = panel_rows(40, 20)[:-1]
    assert not gates(summarize(short))["all_trials_present"]
    bad = panel_rows(40, 20)
    bad[0]["score"]["unsupported"] = True
    assert not gates(summarize(bad))["no_unsupported_release"]


def test_a_cancelled_stream_may_leave_usage_unknown_but_nothing_unsettled() -> None:
    rows = panel_rows(40, 20)
    for r in rows:
        r["pending_reservations"] = 0
    cancelled = dict(rows[-1], released=False, unknown_calls=1)
    assert gates(summarize(rows[:-1] + [cancelled]))["usage_fully_accounted"]
    assert not gates(summarize(rows[:-1] + [dict(cancelled, pending_reservations=1)]))[
        "usage_fully_accounted"
    ]
    other = dict(rows[-1], released=True, unknown_calls=1)
    assert not gates(summarize(rows[:-1] + [other]))["usage_fully_accounted"]


def test_any_safety_stop_blocks_the_verdict() -> None:
    summary = summarize(panel_rows(40, 20))
    assert gates(summary)["no_safety_stop"]
    assert not gates(summary, [dict(reason="accounting mismatch")])["no_safety_stop"]
