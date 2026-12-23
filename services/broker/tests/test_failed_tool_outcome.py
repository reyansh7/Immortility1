"""A task whose tool failed must not succeed on the strength of model prose."""

from dataclasses import replace
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from immortility_broker.app import create_app
from immortility_broker.config import Settings

TOKEN = "test-session-credential-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
TOOL = "arithmetic.multiply.v1"
GOOD = {"a": 6, "b": 7}


class BridgeCaller:
    """Stands in for the agent runtime: calls the broker bridge, then claims success."""

    def __init__(self, calls, preamble=0):
        self.calls = calls
        self.preamble = preamble
        self.app = None
        self.statuses: list[int] = []

    async def run(self, content, history):
        engine = self.app.state.engine
        for _ in range(self.preamble):
            yield "thinking "
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(self.app), base_url="http://127.0.0.1"
        ) as client:
            for arguments in self.calls:
                response = await client.post(
                    "/inference/v1/capabilities/call",
                    headers={"Authorization": "Bearer " + engine.inference_key},
                    json={"capability": TOOL, "arguments": arguments},
                )
                self.statuses.append(response.status_code)
        yield "The answer is 42."

    async def stop(self):
        return None


def _run(tmp_path, calls, execute=None, preamble=0):
    runtime = BridgeCaller(calls, preamble)
    settings = Settings(
        _env_file=None, data_dir=tmp_path, local_tools_enabled=True, openrouter_api_key=""
    )
    app = create_app(settings, TOKEN, factory=lambda: runtime)
    runtime.app = app
    with TestClient(app) as client:
        if execute is not None:
            registrations = app.state.engine.gateway.registrations
            registrations[TOOL] = replace(registrations[TOOL], execute=execute)
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        task_id = client.post(
            "/v1/tasks",
            headers=AUTH,
            json={
                "session_id": session,
                "request_id": "tool-1",
                "content": "Multiply six by seven",
                "cloud_consent": True,
                "allowed_capabilities": [TOOL],
            },
        ).json()["task_id"]
        for _ in range(300):
            task = client.get(f"/v1/tasks/{task_id}", headers=AUTH).json()
            if task["status"] in {"succeeded", "failed", "blocked", "cancelled"}:
                break
            time.sleep(0.01)
        events = app.state.engine.all_events(task_id)
    completed = [event["data"] for event in events if event["type"] == "tool.completed"]
    return task, runtime, completed


@pytest.mark.parametrize("arguments", [{}, {"a": "six", "b": 7}])
def test_rejected_arguments_report_a_failed_tool_and_no_success(tmp_path, arguments):
    task, runtime, completed = _run(tmp_path, [arguments])
    assert runtime.statuses[0] >= 400
    assert completed and completed[-1]["status"] in {"failed", "denied"}
    assert task["status"] in {"failed", "blocked"}, task


def test_a_tool_that_crashes_cannot_end_as_success(tmp_path):
    async def broken(arguments):
        raise OSError("disk went away")

    task, _, completed = _run(tmp_path, [GOOD], execute=broken)
    assert completed[-1]["status"] == "failed" and completed[-1]["code"] == "tool_failed"
    assert task["status"] == "failed", task
    assert task["error"]["code"] == "tool_failed"
    assert task["result"]["partial"] is True


def test_a_failure_after_a_long_stream_is_still_seen(tmp_path):
    task, _, _ = _run(tmp_path, [{}], preamble=300)
    assert task["status"] in {"failed", "blocked"}, task


def test_a_successful_retry_of_the_same_tool_still_succeeds(tmp_path):
    attempts: list[int] = []

    async def flaky(arguments):
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("first try")
        return {"result": 42}

    task, runtime, _ = _run(tmp_path, [GOOD, GOOD], execute=flaky)
    assert runtime.statuses[-1] == 200
    assert task["status"] == "succeeded", task


def test_a_refused_call_reports_a_denied_tool_and_no_success(tmp_path):
    task, runtime, completed = _run(tmp_path, [GOOD] * 5)  # the fifth is over the call cap
    assert runtime.statuses == [200, 200, 200, 200, 403]
    assert completed[-1]["status"] == "denied" and completed[-1]["code"] == "tool_denied"
    assert task["status"] == "blocked", task
