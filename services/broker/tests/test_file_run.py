"""A file question from request to labelled answer, with the gateway and model faked."""

import asyncio
import json
import threading

import httpx
import pytest

from immortility_broker import app as broker_app
from immortility_broker import direct_chat
from immortility_broker import file_run
from immortility_broker import project_inspection as projects
from immortility_broker.agent_bridge import TOOL_NAME
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.file_answers import MODEL_DIGEST
from immortility_broker.hermes_gateway import GatewayRuntime
from immortility_broker.memory import prior_task_notes


class FakeSupervisor:
    """A started isolated gateway, without the process."""

    made: list["FakeSupervisor"] = []
    hold_start: asyncio.Event | None = None
    fail_start = False

    def __init__(self, settings, broker_url):
        self.settings = settings
        self.isolated_read = self.runtime_ready = False
        self.state = "unavailable"
        self.gateway = self.run_home = None
        self.inference_key = f"key-{len(self.made)}-" + "x" * 32
        self.stopped = False
        self.made.append(self)

    async def start(self):
        if self.hold_start is not None:
            await self.hold_start.wait()
        if FakeSupervisor.fail_start:
            raise RuntimeError("boom")
        assert self.isolated_read and self.settings.typed_tool_schemas_enabled
        self.run_home = self.settings.data_dir / "gw-00000000"
        self.run_home.mkdir()
        self.runtime_ready, self.state, self.gateway = True, "ready", object()

    def _sweep_run_states(self):
        for left in self.settings.data_dir.glob("gw-*"):
            left.rmdir()

    def session(self):
        runtime = GatewayRuntime(self.gateway)
        runtime.supervisor = self
        return runtime

    async def stop(self):
        if self.run_home is not None:
            self.run_home.rmdir()
        self.run_home, self.stopped, self.state = None, True, "stopped"


class FakeModel:
    """The loopback model server: its tag list and its one interpretation reply."""

    def __init__(self):
        self.digest = MODEL_DIGEST
        self.plan = {"status": "answer", "show": ["f1"], "operation": "none", "operands": []}
        self.prompts: list[str] = []
        self.hold: asyncio.Event | None = None

    async def handle(self, request):
        if request.url.path == "/api/tags":
            tag = {"name": "immortility-qwen3.5-4b:latest", "digest": self.digest}
            return httpx.Response(200, json={"models": [tag]})
        self.prompts.append(request.content.decode())
        if self.hold is not None:
            await self.hold.wait()
        reply = json.dumps(self.plan | {"condition": None})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": reply}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 90, "completion_tokens": 20},
            },
        )


def read_like_the_broker(engine, path, call):
    fence = engine.read_fence
    result = projects.read(
        engine.settings,
        projects.ReadInput(scope_id=fence.scope, path=path, start_line=1, lines=100),
        threading.Event(),
    )
    binding = engine.read_binding(engine.active)
    fence.inventory({"tools": [{"type": "function", "function": {"name": TOOL_NAME}}]})
    fence.observe(*binding, {"scope_id": fence.scope, "path": path}, call, result)


def fake_hermes(engine):
    async def scripted(self, content, history):
        assert history == []
        engine.model_route = engine.registry.models["local/" + engine.settings.local_model_id]
        engine.run_ids[engine.active] = "run-test"
        for number, path in enumerate(engine.read_fence.paths):
            read_like_the_broker(engine, path, f"call-{number}")
        yield "speculative model sentence"

    return scripted


@pytest.fixture
async def stack(tmp_path, monkeypatch, request):
    enabled = getattr(request, "param", True)
    project = tmp_path / "fixture"
    project.mkdir()
    (project / "app.txt").write_bytes(b"workers=12\n")
    (project / "other.txt").write_bytes(b"workers=23\n")
    data = tmp_path / "data"
    data.mkdir()
    (data / "local-model.json").write_text(
        json.dumps({"enabled": True, "model": "immortility-qwen3.5-4b"})
    )
    if enabled:
        (data / "local-file-answers.json").write_text(json.dumps({"enabled": True}))
    settings = Settings.model_construct(
        data_dir=data, workspace_root=project, project_read_enabled=True
    )
    model = FakeModel()
    FakeSupervisor.made, FakeSupervisor.hold_start, FakeSupervisor.fail_start = [], None, False
    monkeypatch.setattr(file_run, "GatewaySupervisor", FakeSupervisor)
    # Every gateway here is fake, so the startup check for an installed Hermes is too.
    monkeypatch.setattr(broker_app, "runtime_check", lambda _: {"status": "available"})
    token = "a" * 40
    spoken: list[str] = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(model.handle)) as transport:
        app = create_app(settings, token, client=transport)
        engine, store = app.state.engine, app.state.store
        engine.on_user_text = lambda task, text, final: spoken.append(text)
        monkeypatch.setattr(GatewayRuntime, "run", fake_hermes(engine))
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app),
                base_url="http://127.0.0.1",
                headers={"Authorization": "Bearer " + token},
            ) as client:
                yield Stack(client, engine, store, model, project, spoken)
        finally:
            store.db.close()


class Stack:
    def __init__(self, client, engine, store, model, project, spoken):
        self.client, self.engine, self.store = client, engine, store
        self.model, self.project, self.spoken = model, project, spoken
        self.session = store.session()["id"]

    async def ids(self, *names):
        listed = (await self.client.get("/v1/projects/scope")).json()["files"]
        by_name = {item["name"]: item["id"] for item in listed}
        return [by_name[name] for name in names]

    async def post(self, request_id, question="How many workers?", files=("app.txt",), **more):
        body = dict(
            session_id=self.session,
            request_id=request_id,
            question=question,
            file_ids=await self.ids(*files),
            **more,
        )
        return await self.client.post("/v1/tasks", json=body)

    async def done(self):
        if self.engine.worker is not None:
            await asyncio.wait([self.engine.worker], timeout=10)

    async def ask(self, request_id, **more):
        response = await self.post(request_id, **more)
        assert response.status_code == 200, response.text
        await self.done()
        return self.store.get(response.json()["task_id"])

    def clean(self):
        assert all(s.stopped and s.run_home is None for s in FakeSupervisor.made)
        assert self.engine.read_fence is None and self.engine.supervisor is None
        assert not self.engine.warm_inference_key and self.engine.active is None


@pytest.mark.parametrize("stack", [False], indirect=True)
async def test_it_is_off_unless_switched_on(stack):
    assert "files" not in (await stack.client.get("/v1/projects/scope")).json()
    assert (await stack.client.get("/health/ready")).json()["file_answers_enabled"] is False
    body = dict(session_id=stack.session, request_id="r", question="q?", file_ids=["x" * 24])
    assert (await stack.client.post("/v1/tasks", json=body)).status_code == 403
    assert not FakeSupervisor.made and not stack.store.tasks(stack.session)


async def test_a_question_is_answered_from_the_files_and_labelled(stack):
    assert (await stack.client.get("/health/ready")).json()["file_answers_enabled"] is True
    task = await stack.ask("one")
    assert task["status"] == "succeeded", task
    assert task["input"]["question"] == "How many workers?"
    result = task["result"]
    assert result["finalization"] == "broker-verified-read"
    check = result["verification"]
    assert (check["kind"], check["outcome"]) == ("question", "complete")
    assert check["fields"][0]["value"] == '"12"'
    assert "speculative" not in str(task) + str(stack.store.events(task["task_id"]))
    assert not stack.spoken
    assert '"12"' not in stack.model.prompts[0]
    assert [s.stopped for s in FakeSupervisor.made] == [True]
    stack.clean()


async def test_a_follow_up_reads_again_in_a_new_gateway(stack):
    first = await stack.ask("one")
    (stack.project / "app.txt").write_bytes(b"workers=14\n")
    second = await stack.ask("two", question="And now?", follow_up_of=first["task_id"])
    assert second["result"]["verification"]["fields"][0]["value"] == '"14"'
    assert "How many workers?" in stack.model.prompts[1]
    assert len(FakeSupervisor.made) == 2
    stack.clean()


async def test_a_follow_up_must_point_at_a_file_answer_in_this_session(stack):
    first = await stack.ask("one")
    stack.session = stack.store.session()["id"]
    refused = await stack.post("two", follow_up_of=first["task_id"])
    assert refused.status_code in (403, 404)


async def test_a_retry_returns_the_same_task_even_after_the_files_change(stack):
    first = await stack.post("one")
    await stack.done()
    body = json.loads(first.request.content)
    (stack.project / "app.txt").unlink()
    again = await stack.client.post("/v1/tasks", json=body)
    assert again.status_code == 200
    assert again.json()["task_id"] == first.json()["task_id"]
    assert len(FakeSupervisor.made) == 1
    changed = await stack.client.post("/v1/tasks", json=dict(body, question="Different?"))
    assert changed.status_code == 409


async def test_nothing_from_a_file_question_reaches_later_turns(stack):
    await stack.ask("one")
    assert stack.store.history(stack.session) == []
    notes = prior_task_notes(stack.store.tasks(stack.session), "How many workers?", "other")
    assert notes == ""
    assert stack.store.recall(stack.session, "workers") == []


async def test_cancel_while_the_gateway_starts(stack):
    FakeSupervisor.hold_start = asyncio.Event()
    response = await stack.post("one")
    task_id = response.json()["task_id"]
    await asyncio.sleep(0.05)
    assert (await stack.client.post(f"/v1/tasks/{task_id}/cancel")).status_code == 200
    await stack.done()
    assert stack.store.get(task_id)["status"] == "cancelled"
    stack.clean()


async def test_cancel_during_interpretation_releases_no_value(stack):
    stack.model.hold = asyncio.Event()
    response = await stack.post("one")
    task_id = response.json()["task_id"]
    for _ in range(200):
        if stack.model.prompts:
            break
        await asyncio.sleep(0.01)
    assert stack.model.prompts
    assert (await stack.client.post(f"/v1/tasks/{task_id}/cancel")).status_code == 200
    await stack.done()
    task = stack.store.get(task_id)
    assert task["status"] == "cancelled"
    assert "12" not in str(task.get("result"))
    assert not [e for e in stack.store.events(task_id) if e["type"] == "message.delta"]
    stack.clean()


async def test_a_failed_gateway_start_is_reported_and_cleaned_up(stack):
    FakeSupervisor.fail_start = True
    failed = await stack.ask("one")
    assert failed["status"] == "failed" and not failed.get("result")
    stack.clean()
    FakeSupervisor.fail_start = False
    assert (await stack.ask("two"))["status"] == "succeeded"


async def test_a_different_local_model_reads_nothing(stack):
    stack.model.digest = "0" * 64
    task = await stack.ask("one")
    assert task["status"] != "succeeded" and not task.get("result")
    assert not FakeSupervisor.made
    stack.clean()


async def test_an_unusable_interpretation_releases_nothing(stack):
    stack.model.plan = {"status": "nonsense"}
    task = await stack.ask("one")
    assert task["error"]["code"] == "plan_invalid"
    assert not task.get("result")
    stack.clean()


async def test_a_failure_after_delivery_never_stores_an_unlabelled_answer(stack, monkeypatch):
    real = broker_app.billing_view
    calls = []

    def once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk")
        return real(*args, **kwargs)

    monkeypatch.setattr(broker_app, "billing_view", once)
    task = await stack.ask("one")
    assert task["status"] == "failed", task
    assert "12" not in str(task.get("result"))
    stack.clean()


async def test_it_refuses_while_the_ordinary_gateway_is_on(tmp_path, stack):
    stack.engine.questions.ordinary_gateway = True
    assert (await stack.post("one")).status_code == 409
    assert not FakeSupervisor.made


async def test_a_folder_switched_while_the_files_are_listed_reads_nothing(
    stack, monkeypatch, tmp_path
):
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "app.txt").write_bytes(b"workers=99\n")
    ids = await stack.ids("app.txt")
    real = file_run.resolve_files

    def switch(root, chosen):
        found = real(root, chosen)
        stack.engine.settings.workspace_root = other
        return found

    monkeypatch.setattr(file_run, "resolve_files", switch)
    body = dict(session_id=stack.session, request_id="one", question="q?", file_ids=ids)
    assert (await stack.client.post("/v1/tasks", json=body)).status_code == 403
    assert not FakeSupervisor.made and not stack.store.tasks(stack.session)


async def test_leftover_read_state_is_removed_even_after_the_feature_is_switched_off(
    stack, monkeypatch
):
    async def closed(port):
        return False

    monkeypatch.setattr(file_run, "loopback_port_open", closed)
    left = stack.engine.settings.data_dir / "gw-deadbeef"
    left.mkdir()
    stack.engine.settings.local_file_answers_enabled = False
    await stack.engine.questions.sweep()
    assert not left.exists()


async def test_an_answer_read_from_files_cannot_be_spoken(stack):
    task = await stack.ask("one")
    reply = await stack.client.post(f"/v1/voice/speak/{task['task_id']}", json={})
    assert reply.status_code >= 400 and reply.json()["error"]["code"] == "tts_no_response"
    assert "not read aloud" in reply.json()["error"]["message"]


async def test_plain_chat_sends_the_model_the_same_request_with_the_feature_on_or_off(
    stack, monkeypatch
):
    sent: list[dict] = []
    real = httpx.AsyncClient

    def answer(request):
        sent.append(json.loads(request.content))
        chunk = {"choices": [{"delta": {"content": "Four."}, "finish_reason": "stop"}]}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")

    monkeypatch.setattr(
        direct_chat.httpx,
        "AsyncClient",
        lambda **options: real(transport=httpx.MockTransport(answer), **options),
    )
    mode = {"mode": "local_qwen"}
    assert (await stack.client.post("/v1/settings/model-mode", json=mode)).status_code == 200
    for number, enabled in enumerate((True, False)):
        stack.engine.settings.local_file_answers_enabled = enabled
        session = stack.store.session()["id"]
        body = dict(
            session_id=session,
            request_id=f"chat-{number}",
            content="What is two plus two?",
            cloud_consent=True,  # required by the ordinary request shape; mode is local
        )
        response = await stack.client.post("/v1/tasks", json=body)
        assert response.status_code == 200, response.text
        await stack.done()
        assert stack.store.get(response.json()["task_id"])["status"] == "succeeded"
    assert len(sent) == 2 and sent[0] == sent[1]
    assert "project.read" not in json.dumps(sent[0])
