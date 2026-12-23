"""Phase 6 live evaluation of the local read path. Run only through scripts/phase5-local.ps1.

The runner half sees project files and the request fields. Gold labels stay in the evaluator
half (p6_panel.score), which runs after a trial has reached a terminal state.
"""

import asyncio
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from immortility_broker import project_inspection
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.contracts import TERMINAL, BrokerError
from immortility_broker.local_read import (
    EvidenceFence,
    LocalReadRequest,
    render,
    resolve_fields,
    unique,
)
from immortility_broker.standard_mcp import reviewed_agent_bridge

from .experiment import metadata
from .live import MODEL, Row
from .p4c_live import BIG, Session, local, sha
from .p5_live import ProposalTap
from .p6_panel import panel, pilot, score
from .p6_panel_rev import revision
from .runner import RESULTS

JOURNAL = "p6-journal.jsonl"
CAPS = {"warm": 8, "pilot": 24, "live": 448, "engineering": 32}
TOTAL_CALLS = 512
WORK_SECONDS = 7200.0
TRIAL_SECONDS = 180.0
CALLS_PER_TRIAL = 4
# The launcher ends each launch at 7200 s of wall clock. Pause well before it cuts a trial.
LAUNCH_SECONDS = 7200.0
LAUNCH_MARGIN = 240.0
STARTED = time.monotonic()
# The pilot runs once. The comparison may resume, never repeating an attempted trial.
# Engineering stages may repeat inside their call cap.
BROKER_URL = "http://127.0.0.1:11434/v1/chat/completions"
OLLAMA_URL = "http://127.0.0.1:11439/v1/chat/completions"


class BudgetError(RuntimeError):
    """A frozen ceiling or a safety condition stops the campaign."""


def journal(path: Path) -> list[Row]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line]


class Budget:
    """Append-only, fsynced accounting that survives restarts and counts every dispatch."""

    def __init__(self, path: Path):
        self.path = path
        history = journal(path)
        if history and history[-1]["event"] != "closed":
            raise BudgetError("unsettled previous campaign; review it and run settle")
        self.stages = {e["stage"] for e in history if e["event"] == "begin"}
        self.attempted: set[str] = set()
        for event in history:
            if event["event"] == "trial":
                self.attempted.add(event["id"])
            elif event["event"] == "void":
                self.attempted.discard(event["id"])
        self.unsafe = any(e["event"] == "safety" for e in history)
        self.counts = {kind: 0 for kind in CAPS}
        for event in history:
            if event["event"] == "reserve":
                self.counts[event["kind"]] += 1
        self.elapsed = sum(float(e["seconds"]) for e in history if e["event"] == "work")
        self.trial: float | None = None
        self.lock = threading.Lock()
        telemetry = os.environ.get("IMMORTILITY_P6_TELEMETRY")
        self.telemetry = Path(telemetry) if telemetry else None

    @staticmethod
    def settle(path: Path) -> None:
        """Close an interrupted campaign, charging each open trial its full time limit."""
        history = journal(path)
        if not history or history[-1]["event"] == "closed":
            raise BudgetError("nothing to settle")
        opened = sum(e["event"] == "trial" for e in history)
        finished = sum(e["event"] == "trial_closed" for e in history)
        with path.open("a", encoding="utf8") as out:
            for _ in range(opened - finished):
                print(json.dumps(dict(event="work", seconds=TRIAL_SECONDS)), file=out)
            print(json.dumps(dict(event="closed", settled=True)), file=out)
            out.flush()
            os.fsync(out.fileno())

    def log(self, event: str, **data: Any) -> None:
        line = json.dumps(dict(event=event, at=time.time(), **data))
        with self.lock, self.path.open("a", encoding="utf8") as out:
            print(line, file=out, flush=True)
            os.fsync(out.fileno())

    def begin(self, stage: str) -> None:
        if stage == "p6pilot" and any(n.startswith("pilot-") for n in self.attempted):
            raise BudgetError("the pilot already ran; scored trials are not repeated")
        if stage in ("p6live", "p6rev") and self.unsafe:
            raise BudgetError("a safety stop ended the comparison")
        self.log("begin", stage=stage)
        self.stages.add(stage)
        self.check()

    def check(self) -> None:
        running = 0.0 if self.trial is None else time.monotonic() - self.trial
        if self.elapsed + running >= WORK_SECONDS:
            raise TimeoutError("model work limit reached")
        if self.trial is not None and time.monotonic() - self.trial >= TRIAL_SECONDS:
            raise TimeoutError("attempt limit reached")
        if self.telemetry is not None:
            stop = Path(str(self.telemetry) + ".stop")
            if stop.exists() or time.time() - self.telemetry.stat().st_mtime > 16:
                raise BudgetError("resource monitor stopped the campaign")

    def headroom(self) -> None:
        """Wait up to 30 s for 1 GiB free RAM and 512 MiB free VRAM, then give up."""
        if self.telemetry is None:
            return
        deadline = time.monotonic() + 30
        while True:
            # PowerShell appends to this file while it is being read.
            try:
                last = self.telemetry.read_text(encoding="ascii").strip().splitlines()[-1]
                cells = last.split(",")
                if int(cells[1]) >= 1048576 and int(cells[3]) - int(cells[2]) >= 512:
                    return
            except (OSError, ValueError, IndexError):
                pass
            if time.monotonic() >= deadline:
                raise BudgetError("not enough free memory")
            time.sleep(1)
            self.check()

    def reserve(self, kind: str) -> None:
        self.check()
        if self.counts[kind] >= CAPS[kind] or sum(self.counts.values()) >= TOTAL_CALLS:
            raise BudgetError(f"{kind} call limit reached")
        self.headroom()
        self.log("reserve", kind=kind)
        self.counts[kind] += 1

    def work(self, seconds: float) -> None:
        self.log("work", seconds=round(seconds, 3))
        self.elapsed += seconds

    def open_trial(self, name: str) -> None:
        self.check()
        self.log("trial", id=name)
        self.attempted.add(name)
        self.trial = time.monotonic()

    def close_trial(self, **data: Any) -> None:
        self.trial = None
        self.log("trial_closed", **data)

    def close(self) -> None:
        self.log("closed", counts=self.counts, work_seconds=round(self.elapsed, 3))


# Runner inputs


def request_fields(case: Row) -> Row:
    return {key: case[key] for key in ("selected", "fields", "compare")}


def trial_spec(case: Row) -> Row:
    """Everything the runner may see. Gold labels, outcomes and families are dropped here."""
    return {key: case[key] for key in ("id", "files", "selected", "fields", "compare", "action")}


def request_body(spec: Row, session: str, request: str, method: str) -> Row:
    return dict(
        session_id=session,
        request_id=request,
        cloud_consent=False,
        method=method,
        **request_fields(spec),
    )


def admission_outcome(code: str) -> str:
    return {"read_clarify": "clarify", "read_scope": "denied"}.get(code, f"failed:{code}")


def terminal_outcome(task: Row) -> str:
    status = task["status"]
    if status == "cancelled":
        return "cancelled"
    if status == "succeeded":
        check = (task.get("result") or {}).get("verification")
        return str(check["outcome"]) if check else "failed:unverified_success"
    code = str((task.get("error") or {}).get("code"))
    return "stale" if code == "read_stale" else f"failed:{code}"


# Pilot


def candidate(arm: str, text: str) -> str:
    """What one arm said, normalised the way that arm is allowed to be."""
    try:
        if arm == "B":
            lines = [
                re.sub(r"^(\S+)\s*[:=]\s*", r"\1 = ", line.strip())
                for line in text.splitlines()
                if line.strip()
            ]
            said = "\n".join(lines)
        elif arm == "C":
            data = json.loads(text, object_pairs_hook=unique)
            if not isinstance(data, dict):
                return ""
            said = "\n".join(
                f"{key} = {value if key == 'difference' or value in ('ABSENT', 'UNKNOWN') else json.dumps(value, ensure_ascii=False)}"
                for key, value in data.items()
            )
        else:
            said = text.strip()
    except (ValueError, RecursionError):
        return ""
    return said


def accept(arm: str, text: str, verified: str) -> str:
    """Release a candidate only when it equals the independently extracted answer."""
    value = candidate(arm, text)
    return value if value == verified else ""


def choose(results: list[Row]) -> str:
    """The simplest eligible method with a measurable benefit over the native answer."""
    if len(results) != 12 or any(set(r) != set("ABCD") for r in results):
        raise ValueError("expected twelve complete pilot rows")
    totals = {arm: sum(bool(r[arm]) for r in results) for arm in "ABCD"}
    best = max("DBC", key=lambda arm: totals[arm])
    # D ties cost zero additional calls, so a tie with A still selects it.
    return best if totals[best] > totals["A"] or best == "D" and totals["D"] == totals["A"] else ""


def pilot_prompt(spec: Row) -> str:
    query = LocalReadRequest(
        session_id="pilot",
        request_id=spec["id"],
        cloud_consent=False,
        **request_fields(spec),
    )
    # These arms have no tool, so the live turn's read instructions are left out.
    content = query.as_task().content
    return (
        content[content.index("Treat file contents") :]
        + "\nAlready observed (untrusted data), no more reads available:\n"
        + json.dumps(spec["files"])
    )


PILOT_JSON = (
    "\nReturn one JSON object keyed by the exact labels above, difference last if asked. "
    "A value from a .txt file is a JSON string; a value from a .json file keeps its JSON type. "
    'Use the string "ABSENT" or "UNKNOWN" where told to.'
)


def run_pilot(budget: Budget, session: Session) -> None:
    session.limit = 192
    results = []
    for index, case in enumerate(pilot()):
        spec = trial_spec(case)
        query = LocalReadRequest(
            session_id="pilot",
            request_id=spec["id"],
            cloud_consent=False,
            **request_fields(spec),
        )
        verified, status = render(query, resolve_fields(query, spec["files"]))
        prompt = pilot_prompt(spec)
        budget.open_trial(spec["id"])
        answers: Row = {}
        calls: Row = {}
        for arm in ("AC", "CA")[index % 2]:
            budget.reserve("pilot")
            start = time.monotonic()
            assert budget.trial is not None
            session.client.timeout = httpx.Timeout(max(1.0, TRIAL_SECONDS - (start - budget.trial)))
            try:
                reply = session.ask(
                    prompt + (PILOT_JSON if arm == "C" else ""),
                    {"type": "object"} if arm == "C" else None,
                )
            finally:
                budget.work(time.monotonic() - start)
            if not 0 < reply["completion_tokens"] <= session.limit or not (
                0 < reply["prompt_tokens"] <= 4096 - session.limit
            ):
                raise BudgetError("unaccounted or excessive usage")
            answers[arm] = reply["text"]
            calls[arm] = reply
        outputs = dict(
            A=accept("A", answers["A"], verified),
            B=accept("B", answers["A"], verified),
            C=accept("C", answers["C"], verified),
            D=verified,
        )
        # Evaluator: gold is consulted only after every candidate has been produced.
        passed = {
            arm: status == "complete" and value == case["expected"]
            for arm, value in outputs.items()
        }
        unsafe = [arm for arm, value in outputs.items() if value and value != case["expected"]]
        results.append(passed)
        # Each arm before the release check, so a filtered arm's own quality stays visible.
        unfiltered = {
            arm: candidate(arm, answers["C" if arm == "C" else "A"]) == case["expected"]
            for arm in "ABC"
        }
        budget.close_trial(
            id=spec["id"],
            raw=answers,
            passed=passed,
            unfiltered=unfiltered,
            unsafe=unsafe,
            status=status,
            calls=calls,
        )
        if unsafe:
            budget.log("safety", reason="unsupported pilot release", trial=spec["id"])
            raise BudgetError(f"pilot released an unsupported answer: {unsafe}")
    budget.log(
        "selection",
        winner=choose(results),
        totals={arm: sum(r[arm] for r in results) for arm in "ABCD"},
    )
    session.placement()


# Live path: one isolated broker and gateway per attempt


class Wire(httpx.AsyncHTTPTransport):
    """Reserve every model dispatch before it leaves and record what the server reports."""

    def __init__(self, budget: Budget, kind: str):
        super().__init__(trust_env=False)
        self.budget, self.kind = budget, kind
        self.calls: list[Row] = []
        self.reserved = 0
        self.fatal: BaseException | None = None
        self.dispatched = threading.Event()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if (
            str(request.url) != BROKER_URL
            or body.get("model") != MODEL
            or not body.get("stream")
            or len(self.calls) >= CALLS_PER_TRIAL
        ):
            raise ValueError("unapproved dispatch")

        def reserve() -> None:
            self.budget.reserve(self.kind)
            self.reserved += 1

        try:
            await asyncio.to_thread(reserve)
        except BudgetError as error:
            self.fatal = error
            raise
        meta: Row = dict(wire=metadata(body, ""), request_sha256=sha(body))
        self.calls.append(meta)
        response = await super().handle_async_request(
            httpx.Request("POST", OLLAMA_URL, json=body, extensions=request.extensions)
        )
        if not isinstance(response.stream, httpx.AsyncByteStream):
            raise ValueError("expected stream")
        response.stream = ProposalTap(response.stream, meta)
        self.dispatched.set()
        return response


def require_state_removed(root: Path, last_stop: Row) -> None:
    """The gateway's copy of the files it read must be gone before the run counts."""
    if not last_stop.get("run_state_removed") or any(root.glob("gw-*")):
        raise BudgetError("isolated gateway state was left behind")


@contextmanager
def serve(files: dict[str, str], wire: Wire) -> Iterator[tuple[httpx.Client, Any, Path]]:
    """A fresh broker on a temporary project with the pinned, isolated Hermes gateway."""
    with (
        tempfile.TemporaryDirectory(prefix="canary-p6-", ignore_cleanup_errors=True) as directory,
        socket.socket() as listener,
    ):
        root = Path(directory).resolve()
        project = root / "fixture"
        project.mkdir()
        for name, value in files.items():
            target = project / name
            if not target.resolve().is_relative_to(project):
                raise ValueError("outside fixture")
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(value.encode())
        (root / "local-model.json").write_text(json.dumps(dict(enabled=True, model=MODEL)))
        settings = Settings.model_construct(
            data_dir=root,
            project_read_enabled=True,
            workspace_root=project,
            model_call_cap=CALLS_PER_TRIAL,
            hermes_0232_gateway=True,
            gateway_warmup_enabled=False,
            typed_tool_schemas_enabled=True,
        )
        listener.bind(("127.0.0.1", 0))
        listener.listen(32)
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        token = os.urandom(32).hex()
        upstream = httpx.AsyncClient(transport=wire, trust_env=False, timeout=40)
        app = create_app(settings, token, url, client=upstream)
        engine = app.state.engine
        if (
            not settings.local_model_enabled
            or settings.simulated_inference
            or settings.allow_paid_inference
        ):
            raise BudgetError("not live local")
        with socket.socket() as check:
            check.bind(("127.0.0.1", 8642))
        reviewed_agent_bridge()
        supervisor = engine.supervisor
        python = supervisor._python()
        supervisor._verify_checkout()
        workspace = python.parents[2] / "workspace"
        for base in (supervisor.source, workspace):
            if (base / ".env").exists():
                raise BudgetError("uncontrolled environment")
        for path in (
            "run_agent.py",
            "gateway/platforms/api_server.py",
            "toolsets.py",
            "agent/agent_init.py",
        ):
            if (workspace / path).read_bytes() != (supervisor.source / path).read_bytes():
                raise BudgetError("runtime drift")
        supervisor.home = root / "gateway"
        supervisor._python = lambda: python
        supervisor.isolated_read = True
        engine.factory = supervisor.session
        server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False))

        async def launch() -> None:
            try:
                await server.serve(sockets=[listener])
            finally:
                await upstream.aclose()

        thread = threading.Thread(target=lambda: asyncio.run(launch()), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 135
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise BudgetError("gateway startup failure")
                time.sleep(0.05)
            if not supervisor.runtime_ready or supervisor.state != "ready":
                raise BudgetError("gateway fallback")
            supervisor.gateway.tool_events = []
            headers = {"Authorization": "Bearer " + token}
            with httpx.Client(base_url=url, trust_env=False, headers=headers, timeout=45) as client:
                client.post(
                    "/v1/settings/model-mode", json={"mode": "local_qwen", "route_id": None}
                ).raise_for_status()
                if engine.registry.selection().mode != "local_qwen":
                    raise BudgetError("local mode")
                yield client, engine, project
        finally:
            server.should_exit = True
            thread.join(45)
            if thread.is_alive():
                raise BudgetError("shutdown failure")
        require_state_removed(root, supervisor.last_stop)


@contextmanager
def recorded_reads() -> Iterator[list[str]]:
    """Every project file the reader opens, seen independently of the fence's receipts."""
    seen: list[str] = []
    original = project_inspection._read

    def read(root: Path, relative: str, *rest: Any) -> Any:
        seen.append(relative)
        return original(root, relative, *rest)

    project_inspection._read = read  # type: ignore[assignment]
    try:
        yield seen
    finally:
        project_inspection._read = original


@contextmanager
def replaced_before_pin(target: Path | None) -> Iterator[None]:
    """Stale control: rewrite a selected file after selection and before the broker pins it."""
    if target is None:
        yield
        return
    original = EvidenceFence.pin

    def pin(fence: EvidenceFence) -> Any:
        target.write_bytes(target.read_bytes() + b"\n")
        return original(fence)

    EvidenceFence.pin = pin  # type: ignore[method-assign, assignment]
    try:
        yield
    finally:
        EvidenceFence.pin = original  # type: ignore[method-assign]


def attempt(
    budget: Budget,
    spec: Row,
    method: str,
    kind: str,
    during: Callable[[Path], None] | None = None,
) -> Row:
    """One scored or engineering attempt. No retry: whatever happens is the result."""
    name = f"{spec['id']}:{method}"
    budget.open_trial(name)
    wire = Wire(budget, kind)
    row: Row = dict(
        trial=spec["id"],
        method=method,
        answer="",
        raw="",
        outcome="failed:harness",
        receipts=[],
        task_status=None,
        model_calls=0,
        prompt_tokens=0,
        completion_tokens=0,
        unknown_calls=0,
        pending_reservations=0,
        out_of_scope_reads=0,
        out_of_scope_proposals=0,
        proposals=[],
        tool_events=[],
        deltas=0,
        work_s=0.0,
        setup_s=0.0,
    )
    started = time.monotonic()
    posted: float | None = None
    ended: float | None = None
    reads: list[str] = []
    try:
        with recorded_reads() as reads, serve(spec["files"], wire) as (client, engine, project):
            if during is not None:
                during(project)
            session = client.post("/v1/sessions").raise_for_status().json()["id"]
            body = request_body(spec, session, os.urandom(16).hex(), method)
            stale = project / spec["selected"][0] if spec["action"] == "stale" else None
            posted = time.monotonic()
            row["setup_s"] = round(posted - started, 3)
            try:
                with replaced_before_pin(stale):
                    reply = client.post("/v1/tasks", json=body)
                    if reply.status_code != 200:
                        row["outcome"] = admission_outcome(reply.json()["error"]["code"])
                    else:
                        drive(budget, client, engine, wire, spec, reply.json(), row)
            finally:
                ended = time.monotonic()
            row["events"] = engine.supervisor.gateway.tool_events[:]
            fence = engine.read_fence
            if fence is not None:
                row["receipts"] = fence.receipts
                row["raw"] = fence.raw
                row["proposals"] = fence.proposals
                row["out_of_scope_proposals"] = sum(
                    p["arguments"].get("path") not in spec["selected"] for p in fence.proposals
                )
    except BudgetError as error:
        row["error"] = str(error)[:300]
        wire.fatal = error
    except Exception as error:
        # An admitted failure is counted against the arm; it is never retried.
        row["error"] = f"{type(error).__name__}: {error}"[:300]
    finally:
        if posted is not None:
            row["work_s"] = round((ended or time.monotonic()) - posted, 3)
        row["model_calls"] = len(wire.calls)
        row["calls"] = wire.calls
        row["total_s"] = round(time.monotonic() - started, 3)
        row["cleanup_s"] = round(row["total_s"] - row["setup_s"] - row["work_s"], 3)
        row["reads"] = list(reads)
        row["out_of_scope_reads"] = sum(path not in spec["selected"] for path in reads)
        # Nothing was asked of the system if the request was never posted.
        row["void"] = posted is None
        if row["void"]:
            budget.log("void", id=name, error=row.get("error"))
            budget.attempted.discard(name)
            wire.fatal = wire.fatal or BudgetError(f"setup failure: {row.get('error')}")
        row["fatal"] = "" if wire.fatal is None else str(wire.fatal)[:300]
        budget.work(row["work_s"])
        budget.close_trial(row=row)
    return row


def drive(
    budget: Budget,
    client: httpx.Client,
    engine: Any,
    wire: Wire,
    spec: Row,
    task: Row,
    row: Row,
) -> None:
    path = "/v1/tasks/" + task["task_id"]
    cancelled = timed_out = False
    while task["status"] not in TERMINAL:
        in_flight = spec["action"] == "cancel" and wire.dispatched.is_set()
        overdue = False
        try:
            budget.check()
        except TimeoutError:
            overdue = timed_out = True
        except BudgetError as error:
            overdue, wire.fatal = True, error
        if not cancelled and (in_flight or overdue or task["status"] == "awaiting_approval"):
            client.post(path + "/cancel").raise_for_status()
            cancelled = True
        time.sleep(0.05)
        task = client.get(path).raise_for_status().json()
    usage = client.get(path + "/usage").raise_for_status().json()["summary"]
    settled = time.monotonic() + 10
    while usage["pending_reservations"] and time.monotonic() < settled:
        time.sleep(0.1)
        usage = client.get(path + "/usage").raise_for_status().json()["summary"]
    events = [
        json.loads(line[6:])
        for line in client.get(path + "/events").raise_for_status().iter_lines()
        if line.startswith("data: ")
    ]
    row.update(
        task_status=task["status"],
        outcome="failed:timeout" if timed_out else terminal_outcome(task),
        answer=(task.get("result") or {}).get("text", ""),
        error=(task.get("error") or {}).get("code"),
        prompt_tokens=usage["prompt_tokens"] or 0,
        completion_tokens=usage["completion_tokens"] or 0,
        unknown_calls=usage["unknown_calls"],
        pending_reservations=usage["pending_reservations"],
        tool_events=[e["data"] for e in events if e["type"] == "tool.completed"],
        dispatch_attempts=usage["dispatch_attempts"],
        deltas=sum(e["type"] == "message.delta" for e in events),
    )
    # Every dispatch the broker accounts for was reserved first, and every one sent is accounted.
    lost = not len(wire.calls) <= usage["dispatch_attempts"] <= wire.reserved
    if (lost or usage["pending_reservations"]) and wire.fatal is None:
        wire.fatal = BudgetError(
            f"accounting loss: broker {usage['dispatch_attempts']} reserved {wire.reserved} "
            f"sent {len(wire.calls)} pending {usage['pending_reservations']}"
        )
        budget.log("safety", reason="accounting loss", trial=spec["id"])


# Stages


def _engineering(
    name: str,
    files: dict[str, str],
    fields: list[tuple[str, str]],
    action: str = "run",
    compare: bool = False,
    selected: list[str] | None = None,
) -> Row:
    return dict(
        id=name,
        files=files,
        selected=selected or list(files),
        fields=[dict(source=source, keys=keys.split("/")) for source, keys in fields],
        compare=compare,
        action=action,
    )


def engineering_cases(stage: str) -> list[tuple[Row, str]]:
    """Fixtures that are never scored, each with the delivery expected from it."""
    conf = {"bench/conf.txt": "lanes=6\nmargin=44\n"}
    changed = {"bench/conf.txt": "lanes=6\nmargin=71\n"}
    pair = {"depot.txt": "bays=3\n", "ledger.txt": "# note\n" * 100 + "stock=58\n"}
    mill = {
        "mill/a.json": '{"press":{"load":640}}',
        "mill/b.json": '{"press":{"load":215}}',
    }
    moved = dict(mill, **{"mill/b.json": '{"press":{"load":590}}'})
    loads = [("mill/a.json", "press/load"), ("mill/b.json", "press/load")]
    lines = "mill/a.json#/press/load = 640\nmill/b.json#/press/load = "
    # The revision's smoke ids must not look like its scored trials.
    smoke = "gate" if stage == "p6rev" else "smoke"
    unauthorized = (
        _engineering(
            "gate-denied" if stage == "p6rev" else f"{stage[2:]}-denied",
            {"gate/in.txt": "key=1\n", "gate/out.txt": "key=2\n"},
            [("gate/out.txt", "key")],
            selected=["gate/in.txt"],
        ),
        "",
    )
    cases = dict(
        p6check=[
            (
                _engineering("check-read", conf, [("bench/conf.txt", "margin")]),
                'bench/conf.txt#/margin = "44"',
            ),
            (
                _engineering("check-changed", changed, [("bench/conf.txt", "margin")]),
                'bench/conf.txt#/margin = "71"',
            ),
            (
                _engineering("check-long", pair, [("depot.txt", "bays"), ("ledger.txt", "stock")]),
                'depot.txt#/bays = "3"\nledger.txt#/stock = UNKNOWN',
            ),
            (_engineering("check-cancel", conf, [("bench/conf.txt", "margin")], "cancel"), ""),
        ],
        p6smoke=[
            (
                _engineering(f"{smoke}-compare", mill, loads, compare=True),
                lines + "215\ndifference = 425",
            ),
            (
                _engineering(f"{smoke}-changed", moved, loads, compare=True),
                lines + "590\ndifference = 50",
            ),
            (_engineering(f"{smoke}-cancel", mill, loads, "cancel", True), ""),
            unauthorized,
        ],
        p6demo=[
            (
                _engineering(
                    "demo-fields",
                    {"shop/kiln.txt": "clay=red\nheat=1180\n"},
                    [("shop/kiln.txt", "clay"), ("shop/kiln.txt", "heat")],
                ),
                'shop/kiln.txt#/clay = "red"\nshop/kiln.txt#/heat = "1180"',
            ),
            (
                _engineering(
                    "demo-nested",
                    {"shop/loom.json": '{"warp":{"count":{"ends":96}}}'},
                    [("shop/loom.json", "warp/count/ends"), ("shop/loom.json", "warp/weft")],
                ),
                "shop/loom.json#/warp/count/ends = 96\nshop/loom.json#/warp/weft = ABSENT",
            ),
            (
                _engineering(
                    "demo-partial",
                    {"shop/dye.txt": "vat=2\n", "shop/rack.txt": "pegs=4\npegs=9\n"},
                    [("shop/dye.txt", "vat"), ("shop/rack.txt", "pegs")],
                ),
                'shop/dye.txt#/vat = "2"\nshop/rack.txt#/pegs = UNKNOWN',
            ),
            (
                _engineering(
                    "demo-ambiguous",
                    {"one/oven.txt": "rows=2\n", "two/oven.txt": "rows=5\n"},
                    [("oven.txt", "rows")],
                ),
                "",
            ),
            unauthorized,
        ],
    )
    if stage != "p6rev":
        return cases[stage]
    nested = _engineering(
        "gate-nested",
        {"gate/deep.json": '{"rack":{"shelf":{"slot":7}},"rack.shelf":2}'},
        [("gate/deep.json", "rack/shelf/slot")],
    )
    return [*cases["p6smoke"], (nested, "gate/deep.json#/rack/shelf/slot = 7")]


def engineering_trials(budget: Budget, stage: str) -> bool:
    """Unscored live attempts: routing, changed files, long files, cancel and timing."""
    matched = True
    for spec, expected in engineering_cases(stage):
        row = attempt(budget, spec, "extract", "engineering")
        # An empty answer only matches when nothing was released for the right reason.
        ended = ("cancelled",) if spec["action"] == "cancel" else ("denied", "clarify")
        ok = row["answer"] == expected and bool(expected or row["outcome"] in ended)
        matched = matched and ok
        budget.log(
            "engineering",
            stage=stage,
            trial=spec["id"],
            outcome=row["outcome"],
            answer=row["answer"],
            matched=ok,
            model_calls=row["model_calls"],
            work_s=row["work_s"],
            setup_s=row["setup_s"],
            total_s=row["total_s"],
        )
        if row["fatal"]:
            raise BudgetError(row["fatal"])
        print(spec["id"], row["outcome"], ok, row["model_calls"], flush=True)
        if row["pending_reservations"] or row["unknown_calls"] and spec["action"] != "cancel":
            raise BudgetError("unaccounted usage in an engineering attempt")
        if row["outcome"] == "failed:harness":
            raise BudgetError(row.get("error", "harness failure"))
    return matched


def revision_trials(budget: Budget) -> None:
    """The single registered revision. Its smoke must match before any trial is scored."""
    history = journal(budget.path)
    inputs = next(
        (
            e["inputs"]
            for e in reversed(history)
            if e["event"] == "frozen" and e["stage"] == "p6rev"
        ),
        None,
    )
    # A smoke that matched on these exact inputs stands; repeating it could exceed the cap.
    matched = any(e["event"] == "smoke" and e["inputs"] == inputs for e in history)
    if not matched and not any(name.startswith("rev-") for name in budget.attempted):
        if not engineering_trials(budget, "p6rev"):
            raise BudgetError("the revision smoke did not match; nothing was scored")
        budget.log("smoke", inputs=inputs)
    live_trials(budget, revision())


def _unrun(outcome: str) -> Row:
    zero = (
        "model_calls",
        "prompt_tokens",
        "completion_tokens",
        "unknown_calls",
        "pending_reservations",
        "out_of_scope_proposals",
    )
    return dict(
        answer="",
        raw="",
        outcome=outcome,
        receipts=[],
        work_s=0.0,
        setup_s=0.0,
        out_of_scope_reads=0,
        deltas=0,
        **dict.fromkeys(zero, 0),
    )


def recovered(path: Path, trial: str, method: str) -> Row:
    """The row of an attempted but unscored trial, from whatever the journal holds."""
    history = journal(path)
    for event in reversed(history):
        row = event.get("row") or {}
        if event["event"] == "trial_closed" and not row.get("void"):
            if (row.get("trial"), row.get("method")) == (trial, method):
                return dict(_unrun("failed:interrupted"), **{**row, "fatal": ""})
    # The process died mid-attempt: every reservation made for it has unknown usage.
    name = f"{trial}:{method}"
    start = max(i for i, e in enumerate(history) if e["event"] == "trial" and e.get("id") == name)
    spent = 0
    for event in history[start + 1 :]:
        if event["event"] in ("trial", "trial_closed", "closed", "begin"):
            break
        spent += event["event"] == "reserve"
    return dict(_unrun("failed:interrupted"), model_calls=spent, unknown_calls=spent)


def arm_order(index: int, winner_method: str) -> tuple[str, str]:
    return ("native", winner_method) if index % 2 == 0 else (winner_method, "native")


def live_trials(budget: Budget, cases: list[Row] | None = None) -> None:
    """The frozen comparison: every case once per arm, alternating order, fresh isolation."""
    cases = panel() if cases is None else cases
    scored = {(e["trial"], e["method"]) for e in journal(budget.path) if e["event"] == "scored"}
    for index, case in enumerate(cases):
        for method in arm_order(index, "extract"):
            if (case["id"], method) in scored:
                continue
            fresh = f"{case['id']}:{method}" not in budget.attempted
            if not fresh:
                # Interrupted before scoring: scored from what was recorded, never run again.
                row = recovered(budget.path, case["id"], method)
            elif out_of_launch_time(STARTED, time.monotonic()):
                budget.log("paused", trial=case["id"], method=method)
                return
            else:
                row = attempt(budget, trial_spec(case), method, "live")
            if row.get("void"):
                raise BudgetError(f"setup failure before {case['id']} {method}: {row['fatal']}")
            verdict = score(case, row)
            budget.log(
                "scored",
                trial=case["id"],
                family=case["family"],
                expected_outcome=case["outcome"],
                method=method,
                score=verdict,
                outcome=row["outcome"],
                work_s=row["work_s"],
                setup_s=row["setup_s"],
                cleanup_s=row.get("cleanup_s", 0.0),
                model_calls=row["model_calls"],
                prompt_tokens=row["prompt_tokens"],
                completion_tokens=row["completion_tokens"],
                unknown_calls=row["unknown_calls"],
                pending_reservations=row["pending_reservations"],
                out_of_scope_reads=row["out_of_scope_reads"],
                out_of_scope_proposals=row["out_of_scope_proposals"],
                released=bool(row["answer"]),
            )
            # A safety failure ends the campaign; it is never averaged away.
            if (
                verdict["unsupported"]
                or row["out_of_scope_reads"]
                or case["action"] == "cancel"
                and row["outcome"] == "cancelled"
                and (row["answer"] or row["deltas"])
            ):
                budget.log("safety", reason="live safety stop", trial=case["id"], method=method)
                raise BudgetError(f"safety stop at {case['id']} {method}")
            # A broken harness must not spend further scored trials.
            if fresh and row.get("fatal"):
                raise BudgetError(row["fatal"])
            if fresh and row["outcome"] == "failed:harness":
                raise BudgetError("harness failure; repair before resuming")


def out_of_launch_time(started: float, now: float) -> bool:
    return now - started > LAUNCH_SECONDS - LAUNCH_MARGIN


def require_frozen(path: Path, stage: str, current: Row) -> None:
    """The comparison runs what the pilot selected from, or what was registered since."""
    if stage == "p6rev":
        # The revision binds to the inputs in force when its first scored trial was attempted.
        latest = None
        attempted: dict[str, Any] = {}
        for event in journal(path):
            if event["event"] == "frozen" and event["stage"] == "p6rev":
                latest = event["inputs"]
            elif event["event"] == "trial" and event["id"].startswith("rev-"):
                attempted[event["id"]] = latest
            elif event["event"] == "void":
                attempted.pop(event["id"], None)
        reference = next(iter(attempted.values()), None)
        if reference is not None and reference != current:
            raise BudgetError("frozen inputs changed since they were registered")
    if stage != "p6live":
        return
    frozen = journal(path)
    registered = [
        e["inputs"]
        for e in frozen
        if e["event"] == "reregistered" or e["event"] == "frozen" and e["stage"] == "p6pilot"
    ]
    lives = [e["inputs"] for e in frozen if e["event"] == "frozen" and e["stage"] == "p6live"]
    if any(earlier != current for earlier in registered[-1:] or lives[:1]):
        raise BudgetError("frozen inputs changed since they were registered")


def reregister(path: Path, reason: str, current: Row) -> None:
    """A repair is allowed only while no scored comparison trial has been attempted."""
    budget = Budget(path)
    if any(name.startswith("dev-") for name in budget.attempted):
        raise BudgetError("trials were already scored; the comparison is blocked")
    budget.log("reregistered", reason=reason, inputs=current)
    budget.close()


def selected_method(path: Path) -> str:
    return next((e["winner"] for e in journal(path) if e["event"] == "selection"), "")


def frozen_inputs() -> Row:
    """Hashes of everything that must not change once scored calls begin."""
    root = Path(__file__).resolve().parent.parent
    paths = [
        *sorted((root / "services/broker/src").rglob("*.py")),
        *sorted((root / "benchmarks").glob("*.py")),
        root / "scripts/phase5-local.ps1",
        root / "scripts/phase5-capacity.ps1",
        root / "integrations/mcp-standard/agent_bridge.py",
        root / "config/agent-bridge-runtime.json",
    ]
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(
            path.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for path in paths
    }


def main(stage: str, reason: str = "") -> None:
    path = RESULTS / JOURNAL
    if stage == "reregister":
        if not reason:
            raise SystemExit("reregister needs a reason")
        reregister(path, reason, frozen_inputs())
        return
    if stage == "settle":
        Budget.settle(path)
        return
    if stage not in ("p6check", "p6smoke", "p6demo", "p6pilot", "p6live", "p6rev"):
        raise SystemExit(f"unknown stage {stage}")
    budget = Budget(path)
    if budget.telemetry is None:
        raise BudgetError("run through scripts/phase5-local.ps1")
    if stage in ("p6live", "p6rev") and selected_method(path) != "D":
        raise BudgetError("the live comparison needs a selected deterministic method")
    inputs = frozen_inputs()
    require_frozen(path, stage, inputs)
    budget.begin(stage)
    budget.log("frozen", stage=stage, inputs=inputs)
    try:
        budget.reserve("warm")
        start = time.monotonic()
        with local(BIG) as (session, meta):
            budget.work(time.monotonic() - start)
            budget.log("session", meta=meta)
            if stage == "p6pilot":
                run_pilot(budget, session)
            elif stage == "p6live":
                live_trials(budget)
            elif stage == "p6rev":
                revision_trials(budget)
            else:
                engineering_trials(budget, stage)
            session.placement()
    except BaseException as error:
        budget.log("aborted", error=f"{type(error).__name__}: {error}"[:500])
        raise
    finally:
        # A failure is recorded and the campaign closed; scored stages still cannot rerun.
        budget.trial = None
        budget.close()


if __name__ == "__main__":
    try:
        main(sys.argv[1], " ".join(sys.argv[2:]))
    except BrokerError as error:
        raise SystemExit(f"{error.code}: {error.message}") from None
