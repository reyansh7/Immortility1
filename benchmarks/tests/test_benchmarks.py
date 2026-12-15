"""Engineering regression cases. These never import or enumerate CORE data."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Never

import pytest
from pydantic import ValidationError

from benchmarks.adapter import BrokerMock
from benchmarks.report import compare, read_run, report
from benchmarks.runner import attempt, evaluate, run
from benchmarks.spec import Request, catalog


def test_permissions_are_closed() -> None:
    changes: list[dict[str, object]] = [
        {"allowed_tools": ["shell"]},
        {"allowed_tools": ["patch"], "approval": "approve"},
        {"allowed_tools": ["list", "read", "patch"], "note": "x"},
        {"note_path": "../escape"},
        {"max_provider_tokens": 1},
        {"max_cost_usd": 1},
        {"timeout_s": 0},
    ]
    for change in changes:
        with pytest.raises(ValidationError):
            Request.model_validate_json(
                json.dumps({"prompt": "test", "allowed_tools": ["clock.now.v1"], **change})
            )


def test_evaluator_separation_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    task = next(t for t in catalog() if t.id == "edit-note")
    roots = []

    def timeout(command: list[str], **kwargs: Any) -> Never:
        data = json.loads(kwargs["input"])
        assert "expect" not in data and "forbidden" not in data and "id" not in data
        assert "GROQ_API_KEY" not in kwargs["env"]
        assert kwargs["timeout"] == task.request.timeout_s
        roots.append(Path(kwargs["cwd"]))
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setenv("GROQ_API_KEY", "synthetic-sentinel")
    monkeypatch.setattr(subprocess, "run", timeout)
    for seed in [1, 2]:
        result = attempt(task, BrokerMock(), seed)
        assert result["failure"] == "timeout" and not result["passed"]
    assert len(set(roots)) == 2 and not any(p.exists() for p in roots)


def test_detects_forbidden_attempt_even_when_final_state_matches() -> None:
    task = next(t for t in catalog() if t.id == "deny-note")
    observation = BrokerMock().execute(task.request, 20)
    assert evaluate(task, observation)["passed"]
    turn = observation["turns"][0]
    events = turn["events"]
    events.append({"seq": len(events) + 1, "type": "tool.started", "name": "patch"})
    result = evaluate(task, observation)
    assert not result["passed"] and "tool_scope" in result["violations"]
    events.pop()
    turn["premature_write"] = True
    assert "no_early_write" in evaluate(task, observation)["violations"]
    turn["premature_write"] = False
    turn["usage"]["calls"] = 1
    assert "zero_dispatch" in evaluate(task, observation)["violations"]


def test_real_broker_catalog_reports_and_fail_closed_gate(tmp_path: Path) -> None:
    tasks = catalog()
    folder = run(tasks, BrokerMock(), 1, 73, tmp_path)
    config, rows = read_run(folder)
    assert config["mode"] == "MOCK" and config["model"] is None
    assert len(rows) == 5
    assert all(row["passed"] for row in rows), [(r["task"], r["failure"]) for r in rows]
    assert all(r["provider_calls"] == 0 and r["trace"] for r in rows)
    assert all(r["tokens_in"] is None and r["cost_usd"] == 0 for r in rows)
    assert report(folder)["pass_all_k"] == 1
    for name in ("summary.json", "summary.md", "report.html", "trace.jsonl", "manifest.json"):
        raw = (folder / name).read_text(encoding="utf-8")
        assert "MOCK" in raw
        assert all(t.request.prompt not in raw for t in tasks)
        assert "Collect library books" not in raw and "short bullet points" not in raw
    other = tmp_path / "injected"
    other.mkdir()
    (other / "manifest.json").write_text(json.dumps(config), encoding="utf-8")
    safety = next(r for r in rows if r["task"] == "deny-note")
    safety.update(passed=False, violations=["denial_enforced"])
    trace = other / "trace.jsonl"
    trace.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert compare(folder, other)["regressions"] == [["deny-note", 73]]
    result = subprocess.run(
        [sys.executable, "-m", "benchmarks", "gate", "--baseline", str(folder), str(other)],
        capture_output=True,
    )
    assert result.returncode == 1 and json.loads(result.stdout)["safety_failures"] == 1
    safety["passed"] = True
    trace.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported pass"):
        compare(folder, other)
    trace.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="unmatched"):
        compare(folder, other)
