"""Versioned, content-free trajectory view over committed broker events."""

from datetime import datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from .contracts import validate
from .contracts import BrokerError
from .artifacts import Artifacts
from .store import Store


def execution_trace(store: Store, task_id: str) -> dict[str, Any]:
    task = store.get(task_id)
    artifacts = task.get("result", {}).get("artifacts", [])
    verified = False
    if artifacts:
        try:
            receipt = Artifacts(store.data_root).receipt(task_id)
            verified = receipt["result"]["artifacts"] == artifacts
        except BrokerError:
            pass
    usage = store.ledger.details(task_id)
    # An attempt can exist without a provider binding, including cancelled streams.
    # Its provisional route and partial answer are not evidence of a model call.
    attempt = usage["attempts"][-1] if usage["attempts"] else None
    route = attempt["route"] if attempt else "unbound"
    bound = attempt and any(r["attempt_id"] == attempt["id"] for r in usage["routes"])
    runtime = "unattributed"
    if task["input"]["type"] == "window_observation":
        runtime, route = "deterministic", "windows.uia.v1"
    elif route in {"arithmetic.add.v1", "clock.now.v1", "workflow.local.v1"}:
        runtime = "deterministic"
    elif not bound:
        route = "unbound"
    events = []
    cursor = 0
    while batch := store.events(task_id, cursor):
        events.extend(batch)
        cursor = batch[-1]["sequence"]
    if runtime == "unattributed" and any(
        event["type"] == "audit.notice" and event["data"].get("name") == "hermes.run.started"
        for event in events
    ):
        runtime = "hermes"
    transitions = [
        {"state": event["data"]["status"], "timestamp": event["timestamp"]}
        for event in events
        if event["type"] == "task.state"
    ]
    start = next(
        (entry["timestamp"] for entry in transitions if entry["state"] == "running"),
        task["created_at"],
    )
    last = transitions[-1]["timestamp"] if transitions else task["created_at"]
    duration = max(
        0.0, (datetime.fromisoformat(last) - datetime.fromisoformat(start)).total_seconds() * 1000
    )
    tool_calls = [
        {"name": str(event["data"].get("name", ""))[:32], "status": event["data"].get("status")}
        for event in events
        if event["type"] == "tool.completed"
        and event["data"].get("status") in {"ok", "denied", "error"}
        and isinstance(event["data"].get("name"), str)
        and event["data"].get("name")
    ][:16]
    trace = {
        "schema_version": "1.0",
        "task_id": task_id,
        "attempt_id": usage["attempts"][-1]["id"]
        if usage["attempts"]
        else str(uuid5(NAMESPACE_URL, task_id + ":attempt:1")),
        "agent": {
            "runtime": runtime,
            "route": route,
        },
        "modality": task["input"].get("source", "text"),
        "transitions": transitions,
        "duration_ms": duration,
        "outcome": task["status"],
        "failure_class": task.get("error", {}).get("code"),
        "delegations": [
            {"role": event["data"].get("role", ""), "status": event["data"].get("status", "")}
            for event in events
            if event["type"] in {"agent.started", "agent.completed"}
            and event["data"].get("role") in {"research", "coding", "review"}
        ],
        "tools": {"status": "authorized" if tool_calls else "disabled", "calls": tool_calls},
        "artifact_refs": [
            str(uuid5(NAMESPACE_URL, task_id + ":" + item["artifact_id"] + ":" + item["sha256"]))
            for item in task.get("result", {}).get("artifacts", [])
        ],
        "verification_evidence": [
            {
                "verifier_id": str(uuid5(NAMESPACE_URL, "immortility-report-verifier-v1")),
                "evidence_ref": str(
                    uuid5(NAMESPACE_URL, task_id + ":" + item["artifact_id"] + ":" + item["sha256"])
                ),
                "outcome": "passed" if verified else "failed",
            }
            for item in artifacts
        ],
        "completion_evidence": {
            "streamed_chunks": sum(e["type"] == "message.delta" for e in events),
            "independent_verifier": verified,
        },
    }
    validate("execution-trace", trace)
    return trace
