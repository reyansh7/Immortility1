"""One isolated gateway per file question: start, read, answer, stop, delete.

The engine stays the only executor. This owns what surrounds one `execute` call, so that no
gateway, read fence, inference key or Hermes state outlives the question.
"""

from __future__ import annotations

import asyncio
import json
import logging
from functools import partial
from typing import Any

import httpx

from . import project_inspection as projects
from .config import Settings
from .contracts import BrokerError
from .file_answers import (
    QuestionFence,
    QuestionRequest,
    ask_local,
    list_files,
    resolve_files,
    verify_local_model,
)
from .hermes_gateway import GatewaySupervisor, loopback_port_open
from .policy import guard_secret_egress

log = logging.getLogger(__name__)
MAX_CONTEXT = 3  # earlier questions a follow-up may carry
_DONE = ("succeeded", "failed", "cancelled", "blocked", "rate_limited", "disconnected")


def apply_file_answers_flag(settings: Settings) -> None:
    """Off unless the data directory says exactly {"enabled": true}; read at startup only."""
    try:
        data = json.loads(
            (settings.data_dir / "local-file-answers.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError, UnicodeError):
        return
    if isinstance(data, dict) and data.get("enabled") is True:
        settings.local_file_answers_enabled = True


class QuestionRunner:
    def __init__(
        self,
        engine: Any,
        store: Any,
        settings: Settings,
        broker_url: str,
        client: httpx.AsyncClient,
        *,
        ordinary_gateway: bool,
    ):
        self.engine, self.store, self.settings = engine, store, settings
        self.broker_url, self.client = broker_url, client
        self.ordinary_gateway = ordinary_gateway
        self._lock = asyncio.Lock()
        self._running: set[asyncio.Task[None]] = set()

    def files(self) -> list[dict[str, str]]:
        root = self.settings.workspace_root
        if (
            not self.settings.local_file_answers_enabled
            or not self.settings.project_read_enabled
            or root is None
        ):
            return []
        try:
            return list_files(root)
        except (OSError, BrokerError):
            return []

    def _supervisor(self) -> GatewaySupervisor:
        own = self.settings.model_copy(
            update={"hermes_0232_gateway": True, "typed_tool_schemas_enabled": True}
        )
        supervisor = GatewaySupervisor(own, self.broker_url)
        supervisor.isolated_read = True
        return supervisor

    async def sweep(self) -> None:
        """Delete read state a crash left behind, only while no gateway can be using it."""
        # Also when the feature has since been switched off: the leftovers hold file text.
        if self.ordinary_gateway or not any(self.settings.data_dir.glob("gw-*")):
            return
        if await loopback_port_open(8642):
            return
        try:
            self._supervisor()._sweep_run_states()
        except (OSError, BrokerError):
            log.warning("Leftover read state could not be removed", exc_info=True)

    def _require(self) -> None:
        settings = self.settings
        if not settings.local_file_answers_enabled:
            raise BrokerError("read_scope", "File questions are switched off.", 403)
        if self.ordinary_gateway:
            raise BrokerError(
                "read_scope", "File questions cannot run beside the Hermes gateway.", 409
            )
        if not settings.project_read_enabled or settings.workspace_root is None:
            raise BrokerError("read_scope", "Choose a project folder first.", 403)
        if (
            not settings.local_model_enabled
            or settings.local_model_id != Settings.model_fields["local_model_id"].default
            or settings.allow_paid_inference
            or settings.simulated_inference
        ):
            raise BrokerError("read_scope", "File questions need the reviewed local model.", 403)

    def _context(self, request: QuestionRequest) -> list[dict[str, Any]]:
        if request.follow_up_of is None:
            return []
        earlier = self.store.get(request.follow_up_of)
        result = earlier.get("result") or {}
        proof = result.get("verification") or {}
        if (
            earlier["session_id"] != request.session_id
            or earlier["status"] != "succeeded"
            or result.get("finalization") != "broker-verified-read"
            or proof.get("kind") != "question"
        ):
            raise BrokerError("read_scope", "That answer cannot be followed up.", 403)
        item = {
            "question": proof["question"],
            "fields": [f"{f['source']}#/{f['key']}" for f in proof["fields"]],
        }
        return [*earlier["input"].get("question_context", []), item][-MAX_CONTEXT:]

    async def create(self, request: QuestionRequest, *, voice_busy: bool) -> dict[str, Any]:
        self._require()
        encoded = request.model_dump_json()
        secrets = self.settings
        guard_secret_egress(
            [{"content": request.question}],
            [
                key.get_secret_value()
                for key in (
                    secrets.openrouter_api_key,
                    secrets.gemini_api_key,
                    secrets.groq_api_key,
                    secrets.nvidia_api_key,
                )
            ],
        )
        # A retry is answered from the stored task, whatever has happened to the files.
        replay = self.store.db.execute(
            "SELECT request, body FROM tasks WHERE request_id=?", (request.request_id,)
        ).fetchone()
        if replay:
            if replay[0] != encoded:
                raise BrokerError(
                    "idempotency_conflict", "Request ID already has different content."
                )
            return dict(json.loads(replay[1]))
        engine = self.engine
        if engine.active or engine.read_fence is not None:
            raise BrokerError("busy", "One conversation can run at a time; stop it first.", 429)
        if voice_busy:
            raise BrokerError("voice_busy", "Stop the current voice turn before sending text.", 429)
        context = self._context(request)
        root = self.settings.workspace_root
        assert root is not None
        scope = projects.identity(root)
        paths = await asyncio.to_thread(resolve_files, root, request.file_ids)
        # The folder can be switched while it is being listed; the ticks belong to the old one.
        self._require()
        if self.settings.workspace_root != root or projects.identity(root) != scope:
            raise BrokerError("read_scope", "The project folder changed. Select again.", 403)
        if engine.active:  # something else started while the folder was listed
            raise BrokerError("busy", "One conversation can run at a time; stop it first.", 429)
        fence = QuestionFence(
            self.settings,
            request.session_id,
            request.request_id,
            request.question,
            paths,
            context,
        )
        task, _ = self.store.create(
            fence.task(),
            model_selection={"mode": "local_qwen", "route_id": None},
            local_read_json=encoded,
            question=request.question,
            question_context=context,
        )
        task_id = task["task_id"]
        self.store.state(task_id, "queued")
        engine.active, engine.calls, engine.provider_error = task_id, 0, None
        engine.worker = asyncio.create_task(self._run(task, fence))
        self._running.add(engine.worker)
        engine.worker.add_done_callback(self._running.discard)
        return dict(self.store.get(task_id))

    async def _run(self, task: dict[str, Any], fence: QuestionFence) -> None:
        engine, task_id = self.engine, task["task_id"]
        try:
            async with self._lock:
                await verify_local_model(self.client, self.settings)
                supervisor = self._supervisor()
                try:
                    await supervisor.start()
                    fence.ask = partial(ask_local, self.client, self.settings)
                    before = engine.supervisor, engine.warm_inference_key
                    engine.supervisor, engine.read_fence = supervisor, fence
                    engine.warm_inference_key = supervisor.inference_key
                    try:
                        await engine.execute(task, read_runtime=supervisor.session())
                    finally:
                        # No await since the engine let go of the task.
                        engine.supervisor, engine.warm_inference_key = before
                        engine.read_fence = None
                finally:
                    await asyncio.shield(supervisor.stop())
        except Exception as error:
            if self.store.get(task_id)["status"] not in _DONE:
                engine._fail(task_id, error, "")
            else:
                log.warning("File question cleanup failed", exc_info=True)
            if engine.active == task_id:
                engine.active = None
                engine.workflow_wake.set()

    @property
    def running(self) -> bool:
        """Whether a question, including its gateway teardown, is still in progress."""
        return bool(self._running)

    async def close(self) -> None:
        if self._running:
            # Longer than a gateway stop can take, so shutdown does not leave read state.
            await asyncio.wait(list(self._running), timeout=45)
