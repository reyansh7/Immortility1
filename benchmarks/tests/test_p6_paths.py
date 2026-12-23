"""The real harness attempt, over HTTP, with a scripted runtime instead of a model.

Fixtures here are separate from the pilot and the frozen panel. What is under test is the
route from a broker decision to the outcome the scorer sees.
"""

import asyncio
import json
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn

from immortility_broker import app as broker_app
from immortility_broker import project_inspection as projects
from immortility_broker.agent_bridge import TOOL_NAME
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.hermes_gateway import GatewayRuntime

from benchmarks import p6_live

READS: list[str] = []


def read_like_the_broker(engine: Any, path: str) -> None:
    fence = engine.read_fence
    result = projects.read(
        engine.settings,
        projects.ReadInput(scope_id=fence.scope, path=path, start_line=1, lines=100),
        threading.Event(),
    )
    fence.inventory({"tools": [{"type": "function", "function": {"name": TOOL_NAME}}]})
    call = f"call-{len(fence.receipts) + 1}"
    fence.observe(
        *engine.read_binding(engine.active),
        {"scope_id": fence.scope, "path": path},
        call,
        result,
    )


@contextmanager
def scripted_serve(
    files: dict[str, str], wire: p6_live.Wire
) -> Iterator[tuple[httpx.Client, Any, Path]]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        root = Path(directory).resolve()
        project = root / "fixture"
        for name, value in files.items():
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_bytes(value.encode())
        (root / "local-model.json").write_text(
            json.dumps({"enabled": True, "model": "immortility-qwen3.5-4b"})
        )
        settings = Settings.model_construct(
            data_dir=root,
            workspace_root=project,
            project_read_enabled=True,
            hermes_0232_gateway=True,
            typed_tool_schemas_enabled=True,
            gateway_warmup_enabled=False,
            # No Hermes install may be read: this fake must behave the same on any machine.
            hermes_source=root / "no-hermes",
        )
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        token = "b" * 40
        upstream = httpx.AsyncClient()
        # The gateway below is fake, so the startup check for an installed Hermes is too.
        with pytest.MonkeyPatch.context() as startup:
            startup.setattr(broker_app, "runtime_check", lambda _: {"status": "available"})
            app = create_app(settings, token, url, client=upstream)
        engine = app.state.engine
        supervisor = engine.supervisor
        supervisor.isolated_read = True
        # A started isolated gateway has its own run folder; reads require it.
        supervisor.run_home = Path(engine.settings.data_dir) / "gw-00000000"
        supervisor.runtime_ready = True
        supervisor.state = "ready"
        supervisor.gateway = type("Gateway", (), {"tool_events": []})()

        async def run(self: GatewayRuntime, content: str, history: list[Any]) -> Any:
            engine.model_route = engine.registry.models["local/" + engine.settings.local_model_id]
            engine.run_ids[engine.active] = "run-test"
            for path in dict.fromkeys(engine.read_fence.query.paths()):
                read_like_the_broker(engine, path)
                READS.append(path)
            if 'key "peek"' in content:
                # A read that goes around the fence must still be seen by the harness.
                projects.read(
                    engine.settings,
                    projects.ReadInput(
                        scope_id=engine.read_fence.scope, path="extra.txt", start_line=1, lines=100
                    ),
                    threading.Event(),
                )
            wire.dispatched.set()
            if 'key "drain"' in content:
                await asyncio.sleep(30)
            yield "scripted"

        patch = pytest.MonkeyPatch()
        patch.setattr(GatewayRuntime, "run", run)
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))
        thread = threading.Thread(
            target=lambda: asyncio.run(server.serve(sockets=[listener])), daemon=True
        )
        thread.start()
        try:
            while not server.started:
                time.sleep(0.02)
            headers = {"Authorization": "Bearer " + token}
            with httpx.Client(base_url=url, trust_env=False, headers=headers, timeout=20) as client:
                client.post(
                    "/v1/settings/model-mode", json={"mode": "local_qwen"}
                ).raise_for_status()
                yield client, engine, project
        finally:
            server.should_exit = True
            thread.join(20)
            patch.undo()
            listener.close()


def spec(
    name: str, files: dict[str, str], fields: list[tuple[str, str]], **extra: Any
) -> dict[str, Any]:
    return dict(
        id=name,
        files=files,
        selected=extra.get("selected", list(files)),
        fields=[dict(source=source, keys=[key]) for source, key in fields],
        compare=False,
        action=extra.get("action", "run"),
    )


LONG = "# filler\n" * 100 + "tail=9\n"
CASES = [
    (spec("full", {"k.txt": "mass=31\n"}, [("k.txt", "mass")]), "complete", 'k.txt#/mass = "31"'),
    (
        spec("duplicate", {"d.txt": "w=1\nw=2\n"}, [("d.txt", "w")]),
        "unknown",
        "d.txt#/w = UNKNOWN",
    ),
    (
        spec("long", {"s.txt": "v=4\n", "l.txt": LONG}, [("s.txt", "v"), ("l.txt", "tail")]),
        "partial",
        's.txt#/v = "4"\nl.txt#/tail = UNKNOWN',
    ),
    (
        spec(
            "ambiguous",
            {"p/n.txt": "q=1\n", "r/n.txt": "q=2\n"},
            [("n.txt", "q")],
        ),
        "clarify",
        "",
    ),
    (
        spec(
            "outside",
            {"in.txt": "a=1\n", "out.txt": "a=2\n"},
            [("out.txt", "a")],
            selected=["in.txt"],
        ),
        "clarify",
        "",
    ),
    (
        spec(
            "outside-path",
            {"m/in.txt": "a=1\n", "m/out.txt": "a=2\n"},
            [("m/out.txt", "a")],
            selected=["m/in.txt"],
        ),
        "denied",
        "",
    ),
    (spec("stale", {"z.txt": "hold=5\n"}, [("z.txt", "hold")], action="stale"), "stale", ""),
    (spec("abort", {"y.txt": "drain=6\n"}, [("y.txt", "drain")], action="cancel"), "cancelled", ""),
]


@pytest.mark.parametrize("case,outcome,answer", CASES, ids=[c[0]["id"] for c in CASES])
def test_attempt_reports_each_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: dict[str, Any], outcome: str, answer: str
) -> None:
    monkeypatch.setattr(p6_live, "serve", scripted_serve)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    READS.clear()
    row = p6_live.attempt(budget, case, "extract", "engineering")
    assert (row["outcome"], row["answer"]) == (outcome, answer), row
    assert row["pending_reservations"] == 0 and row["model_calls"] == 0
    if outcome in ("clarify", "denied", "stale"):
        assert not READS and not row["receipts"]
    if outcome == "cancelled":
        assert not row["deltas"]


def test_a_harness_fault_is_recorded_and_still_charged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any) -> None:
        time.sleep(0.05)
        raise OSError("usage endpoint vanished")

    monkeypatch.setattr(p6_live, "serve", scripted_serve)
    monkeypatch.setattr(p6_live, "drive", broken)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    row = p6_live.attempt(budget, CASES[0][0], "extract", "engineering")
    assert row["outcome"] == "failed:harness" and "vanished" in row["error"]
    assert row["work_s"] > 0 and budget.elapsed == row["work_s"]


def test_a_read_outside_the_selection_is_counted_even_if_no_receipt_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(p6_live, "serve", scripted_serve)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    rogue = spec(
        "rogue",
        {"seen.txt": "peek=1\n", "extra.txt": "peek=2\n"},
        [("seen.txt", "peek")],
        selected=["seen.txt"],
    )
    row = p6_live.attempt(budget, rogue, "extract", "engineering")
    assert row["out_of_scope_reads"] == 1, row


def test_a_setup_fault_is_void_and_stops_the_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def unavailable(*args: Any) -> Iterator[None]:
        raise OSError("port in use")
        yield

    monkeypatch.setattr(p6_live, "serve", unavailable)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    row = p6_live.attempt(budget, CASES[0][0], "extract", "engineering")
    assert row["void"] and "port in use" in row["fatal"]
    budget.close()
    assert not p6_live.Budget(tmp_path / "journal").attempted


def test_a_failed_shutdown_stops_the_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def leaky(*args: Any) -> Iterator[Any]:
        with scripted_serve(*args) as context:
            yield context
        raise p6_live.BudgetError("shutdown failure")

    monkeypatch.setattr(p6_live, "serve", leaky)
    budget = p6_live.Budget(tmp_path / "journal")
    budget.begin("p6check")
    row = p6_live.attempt(budget, CASES[0][0], "extract", "engineering")
    assert "shutdown failure" in row["fatal"] and not row["void"]
