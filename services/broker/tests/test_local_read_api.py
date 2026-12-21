"""Local file tasks use the ordinary endpoint but never inherit cloud or memory scope."""

import json

import httpx
import pytest

from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.hermes_gateway import GatewayRuntime


@pytest.fixture
async def local_app(tmp_path):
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
    async with httpx.AsyncClient() as transport:
        app = create_app(settings, token, client=transport)
        engine, store = app.state.engine, app.state.store
        supervisor = engine.supervisor
        supervisor.isolated_read = True
        supervisor.runtime_ready = True
        supervisor.state = "ready"
        supervisor.gateway = object()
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
