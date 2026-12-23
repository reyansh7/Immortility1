"""Exercise the ASGI read boundary with a scripted model and real fixture reads."""

import httpx
import pytest

from immortility_broker import run_binding, simulated
from immortility_broker.agent_bridge import tool_spec
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.contracts import TaskRequest
from immortility_broker.policy import MODEL
from immortility_broker.read_fence import READ, ReadFence

CLIENT_TOKEN = "x" * 40
WARM = "w" * 43
CALL = "/inference/v1/capabilities/call"


@pytest.mark.parametrize("case", ["wrong_path", "replay", "late"])
async def test_fenced_relay(tmp_path, monkeypatch, case):
    root = tmp_path / "fixture"
    root.mkdir()
    files = {"app.txt": "port=7402\n"}
    (root / "app.txt").write_bytes(files["app.txt"].encode())
    (root / "other.txt").write_bytes(b"port=8000\n")
    settings = Settings.model_construct(
        data_dir=tmp_path,
        workspace_root=root,
        project_read_enabled=True,
        simulated_inference=True,
        typed_tool_schemas_enabled=True,
    )
    app = create_app(settings, CLIENT_TOKEN)
    store, engine = app.state.store, app.state.engine
    engine.warm_inference_key = WARM
    request = TaskRequest(
        session_id=store.session()["id"],
        request_id="fixture-read",
        content="Read the port from app.txt",
        cloud_consent=True,
        allowed_capabilities=[READ],
    )
    task, _ = store.create(request)
    tid = task["task_id"]
    store.state(tid, "queued")
    store.state(tid, "running")
    engine.open_grant(tid, "standard", 90)
    binding = run_binding.task_binding(engine.run_binding_secret, tid)
    engine.run_bindings[tid] = binding
    fence = ReadFence(
        settings, request.session_id, request.request_id, request.content, files, "7402 [app.txt]"
    )
    engine.read_fence = fence
    fence.start(*engine.read_binding(tid))

    # Both paths are valid project files. Only one is authorized by this task.
    args = {"path": "other.txt" if case == "wrong_path" else "app.txt", "start_line": 1, "lines": 1}
    proposal = {"capability": READ, "arguments": args}
    monkeypatch.setattr(
        simulated,
        "scripted_pieces",
        lambda messages, current: simulated._tool(READ, args, "read-1"),
    )
    completion = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": run_binding.marker(binding)},
            {"role": "user", "content": request.content},
        ],
        "tools": [tool_spec([READ], typed=True)],
    }
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://127.0.0.1",
            headers={"Authorization": "Bearer " + WARM},
        ) as client:
            relay = await client.post("/inference/v1/chat/completions", json=completion)
            assert relay.status_code == 200 and "read-1" in relay.text
            if case == "late":
                # Delay delivery only after the real gateway has completed its read.
                invoke = engine.gateway.invoke

                async def cancel_before_delivery(*a, **kw):
                    result = await invoke(*a, **kw)
                    stop = await client.post(
                        f"/v1/tasks/{tid}/cancel",
                        headers={"Authorization": "Bearer " + CLIENT_TOKEN},
                    )
                    assert stop.status_code == 200 and store.get(tid)["status"] == "cancelled"
                    return result

                monkeypatch.setattr(engine.gateway, "invoke", cancel_before_delivery)
                denied = await client.post(CALL, json=proposal)
            else:
                if case == "replay":
                    first = await client.post(CALL, json=proposal)
                    assert first.status_code == 200 and first.json()["verified"] is True
                denied = await client.post(CALL, json=proposal)
            assert denied.status_code == 403
            if case == "wrong_path":
                assert "read_scope" in denied.text
            if case == "replay":
                assert any(
                    event["data"].get("reason") == "unrelayed_tool_call"
                    for event in store.events(tid)
                    if event["type"] == "audit.notice"
                )
            assert "7402" not in denied.text and "8000" not in denied.text
        events = store.events(tid)
        dispatched = [
            e for e in events if e["type"] == "tool.started" and e["data"].get("attempt_id")
        ]
        released = [
            e for e in events if e["type"] == "tool.completed" and e["data"].get("verified")
        ]
        assert len(dispatched) == (0 if case == "wrong_path" else 1)
        assert len(released) == len(fence.receipts) == (1 if case == "replay" else 0)
        assert not any(e["type"] == "message.delta" for e in events)
    finally:
        store.db.close()
