"""In-process desktop API adapter. Executed in a disposable, environment-filtered child."""

import asyncio
import json
import re
import secrets
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Any

from fastapi.testclient import TestClient

from .adapter import Observation, Turn
from .spec import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/broker/src"))
sys.path.insert(0, str(ROOT / "services/tts/src"))

from immortility_broker.app import create_app  # noqa: E402
from immortility_broker.config import Settings  # noqa: E402
from immortility_broker.contracts import TERMINAL  # noqa: E402


class OfflineSettings(Settings):
    model_config = {**Settings.model_config, "env_file": None}


class FixtureModel:
    """A deliberately limited patch proposer and streaming stub, not a planner."""

    def __init__(self, slow: bool) -> None:
        self.slow = slow
        self.streaming = Event()
        self.stopped = False
        self.context = ""
        self.calls = 0

    async def run(
        self, content: str, history: list[dict[str, str]], role: str | None = None
    ) -> AsyncIterator[str]:
        self.calls += 1
        self.context = content
        if self.slow:
            yield "Draft"
            self.streaming.set()
            await asyncio.sleep(90)
        source, _, instruction = content.rpartition("\nRequest:\n")
        change = re.search(r'Replace "([^"]+)" with "([^"]+)"', instruction)
        if change and "FILE notes.txt\n" in source:
            note = source.split("FILE notes.txt\n", 1)[1].split("\n\nIf one text file", 1)[0]
            updated = note.replace(change[1], change[2])
            yield f"PATCH notes.txt\n<<<\n{updated}\n>>>"
        else:
            yield "Acknowledged."

    async def stop(self) -> None:
        self.stopped = True


def replay(client: TestClient, path: str) -> list[dict[str, Any]]:
    response = client.get(path + "/events").raise_for_status()
    events = []
    for line in response.iter_lines():
        if line.startswith("data: "):
            item = json.loads(line[6:])
            data = item["data"]
            kind = item["type"]
            # Whitelist event metadata. Never serialize deltas, paths, arguments or previews.
            safe = {k: data[k] for k in ("status", "decision") if k in data}
            if kind.startswith(("tool.", "approval.")):
                safe["name"] = data.get("name")
            events.append(dict(seq=item["sequence"], at=item["timestamp"], type=kind, **safe))
    return events


def execute(
    request: Request, seed: int, root: Path, *, profile: dict[str, float] | None = None
) -> Observation:
    def mark(name: str, start: float) -> None:
        if profile is not None:
            profile[name] = round(profile.get(name, 0.0) + 1000 * (time.monotonic() - start), 2)

    state, workspace = root / "state", root / "files"
    workspace.mkdir()
    state.mkdir()
    note = workspace / "notes.txt"
    if request.note is not None:
        note.write_text(request.note, encoding="utf-8")
    turns: list[Turn] = []
    started = time.monotonic()
    for index, prompt in enumerate((request.prompt, request.recall_after_restart)):
        if prompt is None:
            break
        settings = OfflineSettings(
            data_dir=state,
            hermes_source=root / "disabled",
            workspace_root=workspace if request.note else None,
            workspace_tools_enabled=request.note is not None,
            local_tools_enabled="clock.now.v1" in request.allowed_tools,
            memory_v1_enabled=request.recall_after_restart is not None,
        )
        model = FixtureModel(request.cancel_after_delta)
        token = secrets.token_hex(32)
        init = time.monotonic()
        app = create_app(settings, token, factory=lambda: model)
        mark("app_init", init)
        client_start = time.monotonic()
        with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
            mark("client_start", client_start)
            session = client.post("/v1/sessions").raise_for_status().json()["id"]
            body = dict(
                session_id=session,
                request_id=f"dev-{seed}-{index}",
                content=prompt,
                cloud_consent=True,
            )
            submitted = time.monotonic()
            task = client.post("/v1/tasks", json=body).raise_for_status().json()
            path = "/v1/tasks/" + task["task_id"]
            approved = cancelled = False
            premature_write = False
            while task["status"] not in TERMINAL:
                if time.monotonic() - started >= request.timeout_s:
                    client.post(path + "/cancel")
                    raise TimeoutError
                if task["status"] == "awaiting_approval" and not approved:
                    premature_write = (
                        not note.is_file() or note.read_text(encoding="utf-8") != request.note
                    )
                    decision = request.approval if not premature_write else "deny"
                    client.post(
                        path + "/approval", json={"decision": decision or "deny"}
                    ).raise_for_status()
                    approved = True
                elif model.streaming.is_set() and not cancelled:
                    client.post(path + "/cancel").raise_for_status()
                    cancelled = True
                time.sleep(0.01)
                task = client.get(path).raise_for_status().json()
            elapsed = round(1000 * (time.monotonic() - submitted), 2)
            event_start = time.monotonic()
            trace = client.get(path + "/trace").raise_for_status().json()
            usage = client.get(path + "/usage").raise_for_status().json()["summary"]
            events = replay(client, path)
            mark("event_read", event_start)
            first_delta = next((e["at"] for e in events if e["type"] == "message.delta"), None)
            turns.append(
                Turn(
                    status=task["status"],
                    error=trace["failure_class"],
                    events=events,
                    first_delta_ms=(
                        round(
                            1000
                            * (
                                datetime.fromisoformat(first_delta)
                                - datetime.fromisoformat(task["created_at"])
                            ).total_seconds(),
                            2,
                        )
                        if first_delta
                        else None
                    ),
                    duration_ms=elapsed,
                    calls=model.calls,
                    route="fixture" if model.calls else task.get("result", {}).get("model"),
                    usage=usage,
                    premature_write=premature_write,
                    stopped=model.stopped,
                    # Ephemeral evaluator inputs, stripped before persistence.
                    answer=task.get("result", {}).get("text", ""),
                    context=model.context,
                )
            )
    return Observation(
        turns=turns,
        note=note.read_text(encoding="utf-8") if note.exists() else None,
        files=sorted(p.name for p in workspace.iterdir()),
    )


if __name__ == "__main__":
    request = Request.model_validate_json(sys.stdin.buffer.read())
    with tempfile.TemporaryDirectory(prefix="episode-", dir=Path.cwd()) as tmp:
        timings: dict[str, float] | None = {} if sys.argv[2:] == ["--profile"] else None
        start = time.monotonic()
        result = execute(request, int(sys.argv[1]), Path(tmp), profile=timings)
        if timings is not None:
            timings["execute"] = round(1000 * (time.monotonic() - start), 2)
    if timings is None:
        print(json.dumps(result, ensure_ascii=True))
    else:
        start = time.monotonic()
        encoded = json.dumps(result, ensure_ascii=True)
        timings["serialize"] = round(1000 * (time.monotonic() - start), 2)
        print(encoded[:-1] + ', "stages_ms": ' + json.dumps(timings) + "}")
