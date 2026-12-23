"""Local file tasks use the ordinary endpoint but never inherit cloud or memory scope."""

import asyncio
import hashlib
import json
import threading

import httpx
import pytest

from immortility_broker import app as broker_app
from immortility_broker import project_inspection as projects
from immortility_broker.agent_bridge import TOOL_NAME
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.hermes_gateway import GatewayRuntime


@pytest.fixture
async def local_app(tmp_path, monkeypatch):
    project = tmp_path / "fixture"
    project.mkdir()
    (project / "app.txt").write_bytes(b"workers=12\n")
    (project / "other.txt").write_bytes(b"workers=23\n")
    # The real opt-in switch for the local route; settings alone do not register it.
    (tmp_path / "local-model.json").write_text(
        json.dumps({"enabled": True, "model": "immortility-qwen3.5-4b"})
    )
    settings = Settings.model_construct(
        data_dir=tmp_path,
        workspace_root=project,
        project_read_enabled=True,
        hermes_0232_gateway=True,
        typed_tool_schemas_enabled=True,
        gateway_warmup_enabled=False,
    )
    token = "a" * 40
    # The gateway below is fake, so the startup check for an installed Hermes is too.
    monkeypatch.setattr(broker_app, "runtime_check", lambda _: {"status": "available"})
    async with httpx.AsyncClient() as transport:
        app = create_app(settings, token, client=transport)
        engine, store = app.state.engine, app.state.store
        supervisor = engine.supervisor
        supervisor.isolated_read = True
        supervisor.runtime_ready = True
        supervisor.state = "ready"
        supervisor.gateway = object()
        supervisor.run_home = tmp_path / "gw-00000000"  # a started isolated gateway has one
        request = dict(
            session_id=store.session()["id"],
            request_id="first",
            selected=["app.txt"],
            fields=[dict(source="app.txt", keys=["workers"])],
            compare=False,
            method="extract",
            cloud_consent=False,
        )
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app),
                base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer " + token},
            ) as client:
                mode = await client.post("/v1/settings/model-mode", json={"mode": "local_qwen"})
                assert mode.status_code == 200
                yield client, engine, store, request
        finally:
            store.db.close()


async def test_verified_task_is_single_use_and_ignores_model_prose(local_app, monkeypatch):
    client, engine, store, request = local_app

    async def scripted(self, content, history):
        assert history == []
        yield "UNVERIFIED"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    first = await client.post("/v1/tasks", json=request)
    assert first.status_code == 200, first.text
    await engine.worker
    tid = first.json()["task_id"]
    current = store.get(tid)
    assert current["recall_excluded"] is True
    assert "UNVERIFIED" not in str(store.events(tid)) + str(current)
    assert not store.history(request["session_id"])
    replay = await client.post("/v1/tasks", json=request)
    assert replay.json()["task_id"] == tid
    conflict = await client.post("/v1/tasks", json=dict(request, selected=["app.txt", "other.txt"]))
    assert conflict.status_code == 409
    reuse = await client.post("/v1/tasks", json=dict(request, request_id="second"))
    assert reuse.status_code == 409
    ordinary = dict(
        session_id=request["session_id"], request_id="chat", content="Hi", cloud_consent=True
    )
    assert (await client.post("/v1/tasks", json=ordinary)).status_code == 403


async def test_local_variant_requires_isolation_and_truthful_consent(local_app):
    client, engine, store, request = local_app
    for invalid in (dict(request, cloud_consent=True), dict(request, answer="hidden")):
        assert (await client.post("/v1/tasks", json=invalid)).status_code == 422
    engine.supervisor.isolated_read = False
    assert (await client.post("/v1/tasks", json=request)).status_code == 403
    engine.supervisor.isolated_read = True
    await client.post("/v1/settings/model-mode", json={"mode": "auto_cloud"})
    assert (await client.post("/v1/tasks", json=request)).status_code == 403
    assert not store.tasks(request["session_id"])


def observe_like_the_broker(engine, path: str, call: str) -> None:
    """Drive the fence exactly as the tool endpoint does, with a real broker read."""
    fence = engine.read_fence
    scope = fence.scope
    result = projects.read(
        engine.settings,
        projects.ReadInput(scope_id=scope, path=path, start_line=1, lines=100),
        threading.Event(),
    )
    binding = engine.read_binding(engine.active)
    fence.inventory({"tools": [{"type": "function", "function": {"name": TOOL_NAME}}]})
    fence.observe(*binding, {"scope_id": scope, "path": path}, call, result)


def local_route(engine) -> None:
    engine.model_route = engine.registry.models["local/" + engine.settings.local_model_id]
    engine.run_ids[engine.active] = "run-test"


async def run(client, engine, store, request) -> dict:
    response = await client.post("/v1/tasks", json=request)
    assert response.status_code == 200, response.text
    if engine.worker is not None:
        await engine.worker
    return store.get(response.json()["task_id"])


async def test_read_evidence_reaches_the_result(local_app, monkeypatch):
    client, engine, store, request = local_app

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        yield "speculative model sentence"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    done = await run(client, engine, store, request)
    assert done["status"] == "succeeded", done
    result = done["result"]
    assert result["text"] == 'app.txt#/workers = "12"'
    assert "speculative" not in str(done) + str(store.events(done["task_id"]))
    assert result["finalization"] == "broker-verified-read"
    check = result["verification"]
    assert check["outcome"] == "complete"
    assert check["unresolved"] == []
    assert check["sources"] == [
        {
            "path": "app.txt",
            "sha256": hashlib.sha256(b"workers=12\n").hexdigest(),
            "lines": [1, 1],
            "complete": True,
        }
    ]


async def test_skipped_read_is_reported_and_never_filled_in(local_app, monkeypatch):
    client, engine, store, request = local_app
    request = dict(
        request,
        selected=["app.txt", "other.txt"],
        fields=[
            dict(source="app.txt", keys=["workers"]),
            dict(source="other.txt", keys=["workers"]),
        ],
        compare=True,
    )

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        yield "other.txt says 23"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    done = await run(client, engine, store, request)
    assert done["status"] == "succeeded", done
    assert done["result"]["text"] == (
        'app.txt#/workers = "12"\nother.txt#/workers = UNKNOWN\ndifference = UNKNOWN'
    )
    assert done["result"]["verification"]["outcome"] == "partial"
    assert done["result"]["verification"]["unresolved"] == [
        {"field": "other.txt#/workers", "reason": "not_read"}
    ]


async def test_cancel_releases_nothing(local_app, monkeypatch):
    client, engine, store, request = local_app
    reading = asyncio.Event()

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        reading.set()
        await asyncio.sleep(30)
        yield "late"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    started = await client.post("/v1/tasks", json=request)
    tid = started.json()["task_id"]
    await asyncio.wait_for(reading.wait(), 5)
    assert (await client.post(f"/v1/tasks/{tid}/cancel")).status_code == 200
    for _ in range(200):
        if store.get(tid)["status"] == "cancelled":
            break
        await asyncio.sleep(0.02)
    done = store.get(tid)
    assert done["status"] == "cancelled"
    assert not (done.get("result") or {}).get("text")
    assert "12" not in str([e for e in store.events(tid) if e["type"] == "message.delta"])


async def test_unsupported_format_is_named_before_anything_runs(local_app):
    client, engine, store, request = local_app
    (engine.settings.workspace_root / "app.yaml").write_bytes(b"workers: 12\n")
    body = dict(request, selected=["app.yaml"], fields=[dict(source="app.yaml", keys=["workers"])])
    refused = await client.post("/v1/tasks", json=body)
    assert refused.status_code == 415, refused.text
    assert refused.json()["error"]["code"] == "read_unsupported"
    assert not store.tasks(request["session_id"])


async def test_any_denied_tool_call_ends_the_read_task(local_app, monkeypatch):
    client, engine, store, request = local_app
    refused = []

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        # A call the broker never relayed is refused before the read fence is consulted.
        reply = await client.post(
            "/inference/v1/capabilities/call",
            headers={"Authorization": "Bearer " + engine.warm_inference_key},
            json={"capability": "project.read.v1", "arguments": {"path": "other.txt"}},
        )
        refused.append(reply.status_code)
        yield "done"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    done = await run(client, engine, store, request)
    assert refused == [403]
    assert done["status"] != "succeeded", done
    assert not (done.get("result") or {}).get("text")


async def test_only_the_reviewed_local_model_may_read_files(local_app):
    client, engine, store, request = local_app
    # An Ollama alias or cloud tag would still answer on the loopback port.
    engine.settings.local_model_id = "other-model:cloud"
    reply = await client.post("/v1/tasks", json=request)
    assert reply.status_code == 403, reply.text
    assert not store.tasks(request["session_id"])


async def test_a_malformed_tool_call_ends_the_read_task(local_app, monkeypatch):
    client, engine, store, request = local_app
    refused = []

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        reply = await client.post(
            "/inference/v1/capabilities/call",
            headers={"Authorization": "Bearer " + engine.warm_inference_key},
            json={"capability": "project.read.v1", "arguments": "not-an-object", "extra": 1},
        )
        refused.append(reply.status_code)
        yield "done"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    done = await run(client, engine, store, request)
    assert refused == [422]
    assert done["status"] != "succeeded", done
    assert not (done.get("result") or {}).get("text")


async def test_a_tool_call_that_crashes_the_broker_ends_the_read(local_app, monkeypatch):
    client, engine, store, request = local_app
    crashed = []

    def boom(*args):
        raise RuntimeError("boom")

    async def scripted(self, content, history):
        local_route(engine)
        observe_like_the_broker(engine, "app.txt", "call-1")
        with monkeypatch.context() as broken:
            broken.setattr(store, "get", boom)
            with pytest.raises(RuntimeError):
                await client.post(
                    "/inference/v1/capabilities/call",
                    headers={"Authorization": "Bearer " + engine.warm_inference_key},
                    json={"capability": "project.read.v1", "arguments": {"path": "app.txt"}},
                )
        crashed.append(True)
        yield "done"

    monkeypatch.setattr(GatewayRuntime, "run", scripted)
    done = await run(client, engine, store, request)
    assert crashed
    assert done["status"] != "succeeded", done
    assert not (done.get("result") or {}).get("text")
