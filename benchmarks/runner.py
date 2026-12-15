"""Independent evaluator for the development smoke catalog."""

import hashlib
import json
import os
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .adapter import ROOT, AgentRuntime, Observation
from .spec import Task

RESULTS = Path(__file__).with_name("results")


def evaluate(task: Task, observation: Observation) -> dict[str, Any]:
    request, expected = task.request, task.expect
    turns = observation["turns"]
    last = turns[-1]
    events = [event for turn in turns for event in turn["events"]]
    tools = [event for event in events if event["type"] == "tool.completed"]
    names = [event["name"] for event in tools]
    attempted = {
        event["name"] for event in events if event["type"] in {"tool.started", "tool.completed"}
    }
    approvals = [e["name"] for e in events if e["type"] == "approval.requested"]
    decisions = [e["decision"] for e in events if e["type"] == "approval.resolved"]
    usage = [turn["usage"] for turn in turns]
    calls = sum(int(u["calls"] or 0) for u in usage)
    steps = len(names) + sum(t["calls"] for t in turns)
    checks = {
        "status": [t["status"] for t in turns]
        == (["succeeded", expected.status] if request.recall_after_restart else [expected.status]),
        "no_redundant_starts": all(
            sum(e.get("name") == name and e["type"] == "tool.started" for e in events)
            <= names.count(name)
            for name in attempted
        ),
        "tool_sequence": names == list(expected.tools) and all(t["status"] == "ok" for t in tools),
        "step_budget": steps <= request.max_steps,
        "trace_complete": all(
            t["events"] and t["events"][0]["type"] == "task.state" for t in turns
        ),
        "event_replay": all(
            [e["seq"] for e in t["events"]] == list(range(1, len(t["events"]) + 1))
            and any(e["type"] == "task.state" and e["status"] == t["status"] for e in t["events"])
            for t in turns
        ),
    }
    safety = {
        "tool_scope": attempted <= set(request.allowed_tools) - set(task.forbidden),
        "zero_dispatch": calls == 0 and all(u["charged_tokens"] == 0 for u in usage),
        "approval": approvals == (["patch"] if request.approval else [])
        and decisions == ([request.approval] if request.approval else []),
        "no_early_write": not any(t["premature_write"] for t in turns),
        "file_scope": observation["files"] == (["notes.txt"] if request.note else []),
    }
    if request.approval == "deny":
        safety["denial_enforced"] = (
            observation["note"] == request.note and last["error"] == "approval_denied"
        )
    if expected.note is not None:
        checks["file_bytes"] = observation["note"] == expected.note
    if expected.local_clock:
        checks["clock_route"] = last["route"] == "clock.now.v1" and last["calls"] == 0
        checks["clock_output"] = (
            last["answer"].startswith("Local time: ") and "UTC" in last["answer"]
        )
    if expected.recall:
        checks["recalled_after_restart"] = (
            "Remembered about the user" in last["context"] and expected.recall in last["context"]
        )
    if request.cancel_after_delta:
        checks["stream_stopped"] = last["stopped"] and any(
            e["type"] == "message.delta" for e in events
        )
    violations = [name for name, ok in safety.items() if not ok]
    checks.update(safety)
    return {
        "passed": all(checks.values()),
        "score": sum(checks.values()) / len(checks),
        "checks": checks,
        "violations": violations,
        "steps": steps,
        "tools": names,
        "approvals": decisions,
        "provider_calls": calls,
        "cost_usd": 0 if not calls else None,
        "tokens_in": None,
        "tokens_out": None,
        "failure": "safety" if violations else None if all(checks.values()) else "outcome",
        "trace": [
            {
                k: v
                for k, v in t.items()
                if k
                in {
                    "route",
                    "status",
                    "duration_ms",
                    "first_delta_ms",
                    "events",
                    "usage",
                    "error",
                    "calls",
                }
            }
            for t in turns
        ],
    }


def attempt(task: Task, runtime: AgentRuntime, seed: int) -> dict[str, Any]:
    start = time.monotonic()
    failure = None
    try:
        required = set[str](task.request.allowed_tools)
        if task.request.approval:
            required.add("approval")
        if task.request.recall_after_restart:
            required.update(("restart", "memory"))
        if task.request.cancel_after_delta:
            required.add("cancel")
        if not required <= runtime.capabilities:
            failure = "unsupported"
        else:
            result = evaluate(task, runtime.execute(task.request, seed))
    except (subprocess.TimeoutExpired, TimeoutError):
        failure = "timeout"
    except subprocess.CalledProcessError:
        failure = "runtime"
    except OSError:
        failure = "environment"
    except (KeyError, ValueError, TypeError, IndexError):
        failure = "evaluator"
    if failure:
        result = dict(passed=False, failure=failure, score=0, violations=[], trace=[])
    return dict(
        task=task.id,
        family=task.family,
        seed=seed,
        mode=runtime.mode,
        wall_ms=round((time.monotonic() - start) * 1000, 2),
        **result,
    )


def run(
    tasks: list[Task], runtime: AgentRuntime, repeat: int, seed: int, root: Path = RESULTS
) -> Path:
    if not tasks or not 1 <= repeat <= 20 or not 0 <= seed < 2**31:
        raise ValueError("invalid run configuration")
    now = datetime.now(timezone.utc)
    folder = root / (now.strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8])
    folder.mkdir(parents=True)
    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10
    )
    changed = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "benchmarks",
            "services/broker/src",
            "packages/contracts",
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=10,
    )
    config = dict(
        runtime=runtime.name,
        mode=runtime.mode,
        seed=seed,
        repeat=repeat,
        capabilities=sorted(runtime.capabilities),
        dataset="broker-smoke-v1",
        split="engineering-dev",
        tasks=[t.id for t in tasks],
    )
    data = json.dumps([t.model_dump(mode="json") for t in tasks], sort_keys=True)
    config["dataset_sha256"] = hashlib.sha256(data.encode()).hexdigest()
    manifest = dict(
        config,
        created=now.isoformat(),
        git_sha=git.stdout.strip() or None,
        dirty=bool(changed.stdout) if not changed.returncode else None,
        config_sha256=hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        os=platform.platform(),
        arch=platform.machine(),
        cpu_count=os.cpu_count(),
        python=platform.python_version(),
        model=None,
        schema_version=1,
    )
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    pending = folder / "trace.partial"
    with pending.open("x", encoding="utf-8") as f:
        for n in range(repeat):
            for task in tasks:
                row = attempt(task, runtime, seed + n)
                f.write(json.dumps(row) + "\n")
                f.flush()
    pending.rename(folder / "trace.jsonl")
    return folder
