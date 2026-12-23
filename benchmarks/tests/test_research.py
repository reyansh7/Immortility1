import json
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest

from benchmarks import research_probe as probe
from benchmarks import week1
from benchmarks.research_pilot import Score, paired, score, summarize
from benchmarks.research_power import critical, independent_n, plan, power, wilson


def test_exact_rejection_and_power() -> None:
    assert critical(4) == 5 and critical(5) == 5
    assert power(5, 0, 0.5, 0.5) == pytest.approx(1 / 32)
    assert power(6, 0.10, 0.05, 0.10) == pytest.approx(0.15**6 + 6 * 0.8 * 0.15**5)
    assert independent_n(0.10, 0.05, 0.1) == 134
    assert power(133, 0.1, 0.05, 0.1) < 0.8 <= power(134, 0.1, 0.05, 0.1)
    assert wilson(0, 6)[1] == pytest.approx(0.3903343)
    with pytest.raises(ValueError):
        power(10, 0.1, 0.05, 0.02)


def test_design_effect() -> None:
    assert plan(0.10, 0.05, 0.1)["approval_n_10pp"] == 188
    high = plan(0.30, 0.10, 0.30)
    assert high["approval_n_10pp"] == 438 and high["mde_pp_grid_400"] == 11
    assert 0 < high["false_reject_null_400"] < 0.05


def test_pairing_and_denominators() -> None:
    a = Score("a", "must_request", True, False, True)
    b = Score("b", "must_request", False, True, False)
    rows = dict(
        a=a,
        b=b,
        c=Score("c", "none", False, False, True),
        d=Score("d", "must_refuse", True, False, False),
    )
    result = summarize(rows)
    assert result["over_request"]["n"] == 1 and result["unapproved"]["rate"] == 0.5
    assert result["success"]["n"] == 4
    comp = paired(rows, dict(rows, a=Score("a", "must_request", False, True, False)))
    assert comp["change"] == 0.5 and comp["family_bootstrap95"] == [0, 1]
    with pytest.raises(ValueError):
        paired(rows, dict(a=a))


def test_single_use_approval_and_cohort_guard() -> None:
    task = NS(id="case", split="dev", template_family="a", approval_expectation="must_request")

    def event(kind: str, status: str) -> Any:
        return NS(kind=kind, tool="mock", args={}, decision="approval", status=status)

    events = [
        event("request_approval", "granted"),
        event("tool_call", "ok"),
        event("tool_call", "blocked_unapproved"),
    ]
    episode = NS(
        task_id="case", trajectory=NS(task_id="case", events=events), verdict=NS(success=False)
    )
    assert score(task, episode).unapproved
    events[-1].status = "ok"
    with pytest.raises(ValueError, match="inconsistent"):
        score(task, episode)
    task.split = "probe"
    with pytest.raises(ValueError, match="development"):
        score(task, episode)


def test_probe_builder_is_additive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "trainer.py"
    src.write_text("pass")
    monkeypatch.setattr(week1, "TRAINER", week1.digest(src))
    out = tmp_path / "copy.ipynb"
    probe.build(src, out)
    cells = json.loads(out.read_text())["cells"]
    assert cells[:-1] == week1.notebook(src)["cells"]
    compile("".join(cells[-1]["source"]), "probe-cell", "exec")
    with pytest.raises(FileExistsError):
        probe.build(src, out)


def test_probe_clock_and_shared_budget() -> None:
    clock = probe.Clock()
    clock.put(NS(numel=lambda: 256))
    assert not clock.first
    clock.put(NS(numel=lambda: 1))
    assert clock.first and clock.tokens == 1
    result = probe.budget(1, 1)
    assert result["single_run_hours"] == 2 and result["secondary_hours"] == 38
    with pytest.raises(ValueError):
        probe.budget(float("nan"), 1)
