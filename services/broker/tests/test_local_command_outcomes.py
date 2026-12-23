"""A local command that was denied or failed is not a cancelled one."""

import json

import immortility_broker.app as app_module
from immortility_broker.contracts import BrokerError

from test_m2_pointer import _client, _events, _submit, _wait

SETTLED = {"succeeded", "failed", "blocked", "cancelled", "disconnected"}


def _outcome(client, headers, task_id):
    task = _wait(client, headers, task_id, SETTLED)
    tools = [
        event["data"]
        for event in _events(client, headers, task_id)
        if event["type"] == "tool.completed"
    ]
    return task, tools


def test_a_denied_pointer_move_is_blocked_not_cancelled(tmp_path, monkeypatch):
    client, headers, moves = _client(tmp_path, monkeypatch)
    with client:
        task = _submit(client, headers, "move the mouse to 10, 10")
        _wait(client, headers, task["task_id"], {"awaiting_approval"})
        client.post(
            f"/v1/tasks/{task['task_id']}/approval", headers=headers, json={"decision": "deny"}
        )
        done, _ = _outcome(client, headers, task["task_id"])
    assert moves == []
    assert done["status"] == "blocked", done
    assert done["error"]["code"] == "approval_denied"


def test_an_explicit_cancel_still_ends_cancelled(tmp_path, monkeypatch):
    client, headers, moves = _client(tmp_path, monkeypatch)
    with client:
        task = _submit(client, headers, "move the mouse to 10, 10")
        _wait(client, headers, task["task_id"], {"awaiting_approval"})
        client.post(f"/v1/tasks/{task['task_id']}/cancel", headers=headers).raise_for_status()
        done, _ = _outcome(client, headers, task["task_id"])
    assert moves == []
    assert done["status"] == "cancelled", done


def _resources(tmp_path, monkeypatch, failure):
    (tmp_path / "laptop.json").write_text(json.dumps({"enabled": True}))

    def broken():
        raise failure

    monkeypatch.setattr(app_module, "resource_summary", broken)
    client, headers, _ = _client(tmp_path, monkeypatch, enabled=False)
    with client:
        task = _submit(client, headers, "Which application is using the most memory?")
        return _outcome(client, headers, task["task_id"])


def test_a_local_command_that_crashes_is_failed_with_a_failed_tool(tmp_path, monkeypatch):
    done, tools = _resources(tmp_path, monkeypatch, OSError("counters unavailable"))
    assert done["status"] == "failed", done
    assert done["error"]["code"] == "runtime_error"
    assert [(tool["name"], tool["status"]) for tool in tools] == [("laptop.resources.v1", "failed")]


def test_a_local_command_that_is_refused_is_blocked(tmp_path, monkeypatch):
    refusal = BrokerError("tool_denied", "Not allowed here.", 403)
    done, tools = _resources(tmp_path, monkeypatch, refusal)
    assert done["status"] == "blocked", done
    assert [(tool["status"], tool["code"]) for tool in tools] == [("denied", "tool_denied")]
