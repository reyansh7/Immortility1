"""Exercise the real broker with an isolated, local-only canary and no tools."""

import asyncio
import json
import os
import secrets
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from .live import MODEL, Ask, Row
from .worker import OfflineSettings
from immortility_broker.app import create_app
from immortility_broker.contracts import TERMINAL


def turn(client: httpx.Client, prompt: str, hermes: bool) -> Row:
    sid = client.post("/v1/sessions").raise_for_status().json()["id"]
    body = dict(
        session_id=sid,
        request_id=secrets.token_hex(16),
        content=prompt,
        allowed_capabilities=[],
        cloud_consent=True,
        budget_mode="fast",
    )
    task = client.post("/v1/tasks", json=body).raise_for_status().json()
    path = "/v1/tasks/" + task["task_id"]
    deadline = time.monotonic() + 90
    while task["status"] not in TERMINAL:
        if time.monotonic() >= deadline or task["status"] == "awaiting_approval":
            client.post(path + "/cancel").raise_for_status()
            raise TimeoutError
        time.sleep(0.04)
        task = client.get(path).raise_for_status().json()
    usage = client.get(path + "/usage").raise_for_status().json()["summary"]
    events = [
        json.loads(line[6:])
        for line in client.get(path + "/events").raise_for_status().iter_lines()
        if line.startswith("data: ")
    ]
    delta = next((e["timestamp"] for e in events if e["type"] == "message.delta"), None)
    first = (
        round(
            (
                datetime.fromisoformat(delta) - datetime.fromisoformat(task["created_at"])
            ).total_seconds()
            * 1000,
            2,
        )
        if delta
        else None
    )
    runs = sum(e["data"].get("name") == "hermes.run.started" for e in events)
    tools = sum(e["type"] == "tool.completed" for e in events)
    result = task.get("result") or {}
    error = None
    if task["status"] != "succeeded":
        error = (task.get("error") or {}).get("code") or task["status"]
    elif (
        (result.get("provider"), result.get("model"), result.get("inference_category"))
        != ("local", MODEL, "live_model")
        or not usage["calls"]
        or bool(runs) != hermes
    ):
        error = "wrong_route"
    elif tools or any(e["type"].startswith("approval.") for e in events):
        error = "unexpected_action"
    return dict(
        text=result.get("text", ""),
        error=error,
        first_delta_ms=first,
        calls=usage["calls"],
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        tools=tools,
        hermes_runs=runs,
    )


@contextmanager
def serve(hermes: bool) -> Iterator[Ask]:
    with tempfile.TemporaryDirectory(prefix="canary-live-") as scratch, socket.socket() as listener:
        root = Path(scratch)
        (root / "local-model.json").write_text(json.dumps(dict(enabled=True, model=MODEL)))
        if hermes:
            (root / "hermes-gateway.json").write_text(
                json.dumps(dict(enabled=True, version="0.23.2", warmup=False))
            )
        settings = OfflineSettings(
            data_dir=root,
            hermes_source=Path(os.environ["LOCALAPPDATA"]) / "hermes" / "hermes-agent",
        )
        token = secrets.token_hex(32)
        listener.bind(("127.0.0.1", 0))
        listener.listen(64)
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        app = create_app(settings, token, url)
        if (
            not settings.local_model_enabled
            or settings.simulated_inference
            or settings.hermes_0232_gateway != hermes
        ):
            raise RuntimeError("invalid_canary")
        if any(
            getattr(settings, field)
            for field in ("openrouter_api_key", "gemini_api_key", "groq_api_key", "nvidia_api_key")
        ):
            raise RuntimeError("invalid_canary")
        supervisor: Any = app.state.engine.supervisor
        if hermes:
            # Keep the reviewed interpreter, redirect generated files away from the desktop profile.
            interpreter = supervisor._python()
            supervisor.home = root / "gateway"
            supervisor._python = lambda: interpreter
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        thread = threading.Thread(
            target=lambda: asyncio.run(server.serve(sockets=[listener])), daemon=True
        )
        thread.start()
        try:
            deadline = time.monotonic() + 125
            while not server.started:
                if time.monotonic() > deadline or not thread.is_alive():
                    raise RuntimeError("startup_failed")
                time.sleep(0.05)
            with httpx.Client(
                base_url=url,
                trust_env=False,
                headers={"Authorization": f"Bearer {token}"},
                timeout=30,
            ) as client:
                client.post(
                    "/v1/settings/model-mode", json={"mode": "local_qwen", "route_id": None}
                ).raise_for_status()
                yield lambda prompt: turn(client, prompt, hermes)
        finally:
            server.should_exit = True
            thread.join(30)
            if thread.is_alive():
                raise RuntimeError("shutdown_failed")
