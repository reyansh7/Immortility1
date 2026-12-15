"""Runtime boundary and bounded execution. No checker or oracle is passed to a worker."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Protocol, TypedDict

from .spec import Request

ROOT = Path(__file__).resolve().parents[1]


class Turn(TypedDict):
    status: str
    error: str | None
    events: list[dict[str, Any]]
    duration_ms: float
    first_delta_ms: float | None
    calls: int
    route: str | None
    usage: dict[str, int | None]
    premature_write: bool
    stopped: bool
    answer: str
    context: str


class Observation(TypedDict):
    turns: list[Turn]
    note: str | None
    files: list[str]


class AgentRuntime(Protocol):
    name: str
    mode: str
    capabilities: frozenset[str]

    def execute(self, request: Request, seed: int) -> Observation: ...


class BrokerMock:
    name = "immortility-broker/fixture-v1"
    mode = "MOCK"
    capabilities = frozenset(
        {"clock.now.v1", "list", "read", "patch", "approval", "restart", "memory", "cancel"}
    )

    def execute(self, request: Request, seed: int) -> Observation:
        # The workspace and broker SQLite database are disposable even on timeout.
        with tempfile.TemporaryDirectory(prefix="immortility-bench-") as scratch:
            env = {
                k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH"}
            }
            env.update(
                PYTHONPATH=str(ROOT),
                PYTHONUTF8="1",
                PYTHONNOUSERSITE="1",
                TEMP=scratch,
                TMP=scratch,
                TMPDIR=scratch,
                USERPROFILE=scratch,
                HOME=scratch,
                LOCALAPPDATA=scratch,
                APPDATA=scratch,
            )
            result = subprocess.run(
                [sys.executable, "-m", "benchmarks.worker", str(seed)],
                cwd=scratch,
                input=request.model_dump_json().encode(),
                capture_output=True,
                timeout=request.timeout_s,
                env=env,
                check=True,
            )
            payload = json.loads(result.stdout)
            return Observation(turns=payload["turns"], note=payload["note"], files=payload["files"])
