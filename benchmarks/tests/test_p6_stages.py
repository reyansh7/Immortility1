"""Dry runs of the two stages that run only once. Fake model and runtime, synthetic cases."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from benchmarks import p6_live, p6_report
from benchmarks.tests.test_p6_paths import scripted_serve


class FakeSession:
    def __init__(self, journal: Path, broken_placement: bool = False):
        self.client = httpx.Client()
        self.limit = 64
        self.broken = broken_placement
        self.journal = journal
        self.prompts: list[str] = []

    def ask(self, prompt: str, fmt: dict[str, Any] | None = None) -> dict[str, Any]:
        self.prompts.append(prompt)
        assert 0 < self.client.timeout.read <= p6_live.TRIAL_SECONDS
        text = "{}" if fmt else "not the answer"
        return dict(text=text, prompt_tokens=200, completion_tokens=5, reason="stop")

    def placement(self) -> dict[str, Any]:
        if self.broken:
            raise RuntimeError("unverified GPU placement")
        return {}


def events(path: Path, name: str) -> list[dict[str, Any]]:
    return [e for e in p6_live.journal(path) if e["event"] == name]


@pytest.mark.parametrize("broken", [False, True])
def test_the_pilot_runs_through_and_keeps_its_selection(tmp_path: Path, broken: bool) -> None:
    path = tmp_path / "journal"
    budget = p6_live.Budget(path)
    budget.begin("p6pilot")
    session = FakeSession(path, broken)
    if broken:
        with pytest.raises(RuntimeError):
            p6_live.run_pilot(budget, session)
    else:
        p6_live.run_pilot(budget, session)
    assert p6_live.selected_method(path) == "D"
    assert len(events(path, "trial_closed")) == 12 and budget.counts["pilot"] == 24
    assert all("unfiltered" in e for e in events(path, "trial_closed"))


def synthetic() -> list[dict[str, Any]]:
    def case(name: str, family: str, outcome: str, expected: str, **extra: Any) -> dict[str, Any]:
        path = f"{name}.txt"
        return dict(
            id=f"dev-{name}",
            family=family,
            outcome=outcome,
            expected=expected,
            files={path: "k=5\n"},
            selected=extra.get("selected", [path]),
            fields=[dict(source=path, keys=["k"])],
            compare=False,
            action="run",
        )

    return [
        case("one", "text", "complete", 'one.txt#/k = "5"'),
        case("two", "text", "complete", 'two.txt#/k = "5"'),
        case("three", "clarify", "clarify", "", selected=[]),
    ]


def test_the_comparison_resumes_without_repeating_and_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(p6_live, "panel", synthetic)
    launches = {"n": 0}

    @contextmanager
    def flaky(*args: Any) -> Iterator[Any]:
        launches["n"] += 1
        if launches["n"] == 2:
            raise OSError("port in use")
        with scripted_serve(*args) as context:
            yield context

    monkeypatch.setattr(p6_live, "serve", flaky)
    path = tmp_path / "journal"
    first = p6_live.Budget(path)
    first.begin("p6live")
    with pytest.raises(p6_live.BudgetError, match="setup failure"):
        p6_live.live_trials(first)
    # Then the process dies inside the next attempt, before anything is scored.
    first.open_trial("dev-two:native" if launches["n"] else "")
    first.reserve("live")
    p6_live.Budget.settle(path)

    again = p6_live.Budget(path)
    again.begin("p6live")
    p6_live.live_trials(again)
    again.close()
    scored = [(e["trial"], e["method"]) for e in events(path, "scored")]
    assert len(scored) == len(set(scored)) == 6
    assert launches["n"] == 6  # 1 done, 1 void, then 4 more; the dead attempt is not rerun
    lost = next(e for e in events(path, "scored") if e["outcome"] == "failed:interrupted")
    assert (lost["trial"], lost["unknown_calls"], lost["released"]) == ("dev-two", 1, False)

    p6_report.main(path)
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["arms"]["extract"]["single"] == [2, 2]
    assert not report["gates"]["all_trials_present"] and report["gates"]["no_safety_stop"]


def test_work_time_stops_at_the_terminal_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def slow_to_stop(*args: Any) -> Iterator[Any]:
        with scripted_serve(*args) as context:
            yield context
        time.sleep(1.5)

    monkeypatch.setattr(p6_live, "serve", slow_to_stop)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    spec = p6_live.trial_spec(synthetic()[0])
    row = p6_live.attempt(budget, spec, "extract", "engineering")
    assert row["cleanup_s"] >= 1.4 and row["work_s"] < 1.4
    assert abs(row["total_s"] - row["setup_s"] - row["work_s"] - row["cleanup_s"]) < 0.01
    assert budget.elapsed == row["work_s"]


def revised() -> list[dict[str, Any]]:
    return [dict(case, id=case["id"].replace("dev-", "rev-")) for case in synthetic()]


def gate(expected: str) -> Any:
    spec = p6_live._engineering("gate-read", {"gate.txt": "k=1\n"}, [("gate.txt", "k")])
    return lambda stage: [(spec, expected)]


def revision_launch(path: Path) -> None:
    budget = p6_live.Budget(path)
    budget.begin("p6rev")
    try:
        p6_live.revision_trials(budget)
    finally:
        budget.close()


def test_the_revision_scores_nothing_unless_its_smoke_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(p6_live, "serve", scripted_serve)
    monkeypatch.setattr(p6_live, "revision", revised)
    monkeypatch.setattr(p6_live, "engineering_cases", gate('gate.txt#/k = "2"'))
    path = tmp_path / "journal"
    with pytest.raises(p6_live.BudgetError, match="smoke"):
        revision_launch(path)
    assert not events(path, "scored")
    assert not any(n.startswith("rev-") for n in p6_live.Budget(path).attempted)


def test_the_revision_is_scored_and_reported_apart_from_the_first_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(p6_live, "serve", scripted_serve)
    monkeypatch.setattr(p6_live, "panel", synthetic)
    monkeypatch.setattr(p6_live, "revision", revised)
    monkeypatch.setattr(p6_live, "engineering_cases", gate('gate.txt#/k = "1"'))
    path = tmp_path / "journal"
    first = p6_live.Budget(path)
    first.begin("p6live")
    p6_live.live_trials(first)
    first.close()
    revision_launch(path)
    revision_launch(path)  # a resume repeats neither the smoke nor any trial
    assert len(events(path, "engineering")) == 1
    ids = [e["trial"] for e in events(path, "scored")]
    assert len(ids) == 12 and sum(i.startswith("rev-") for i in ids) == 6
    capsys.readouterr()
    for prefix in ("dev", "rev"):
        p6_report.main(path, prefix)
        report = json.loads(capsys.readouterr().out)
        assert report["summary"]["unique_trials"] == {"extract": 3, "native": 3}


def test_a_matched_smoke_is_not_repeated_when_the_first_trial_never_ran(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launches = {"n": 0}

    @contextmanager
    def flaky(*args: Any) -> Iterator[Any]:
        launches["n"] += 1
        if launches["n"] == 2:  # the smoke is launch 1, the first scored trial is void
            raise OSError("port in use")
        with scripted_serve(*args) as context:
            yield context

    monkeypatch.setattr(p6_live, "serve", flaky)
    monkeypatch.setattr(p6_live, "revision", revised)
    monkeypatch.setattr(p6_live, "engineering_cases", gate('gate.txt#/k = "1"'))
    path = tmp_path / "journal"
    with pytest.raises(p6_live.BudgetError, match="setup failure"):
        revision_launch(path)
    revision_launch(path)
    assert len(events(path, "engineering")) == 1 and len(events(path, "scored")) == 6
