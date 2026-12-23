"""Benchmark preflight and run-hygiene helpers shared by the Phase 4 runners.

`preflight` refuses to start a measured run unless the verified local model is on the expected
accelerator: pinned digest and quantization, 4096 context, essentially fully GPU-resident, and measured
decode throughput above a floor. A run that may legitimately use CPU must say so (`require_gpu=False`)
and the record labels it, so CPU and GPU latencies are never silently pooled.
"""

import sys
import time
from collections.abc import Callable
from typing import Any, TypeVar

import httpx

from .live import DIGEST, MODEL, Row, verify

T = TypeVar("T")
QUANT = "Q4_K_M"
CONTEXT = 4096
MIN_RESIDENT = 0.95
MIN_TPS = 30.0  # Phase 3 portable CUDA measured ~66 tok/s; CPU-only decode is far below this


class PreflightError(RuntimeError):
    pass


def preflight(client: httpx.Client, *, require_gpu: bool = True, min_tps: float = MIN_TPS) -> Row:
    try:
        verify(client)
    except RuntimeError as exc:
        raise PreflightError("unverified local model digest") from exc
    if client.get("/api/ps").raise_for_status().json()["models"]:
        raise PreflightError("runtime not idle: another model is loaded")
    quant = (
        client.post("/api/show", json=dict(model=MODEL))
        .raise_for_status()
        .json()["details"]["quantization_level"]
    )
    if quant != QUANT:
        raise PreflightError(f"quantization {quant} != {QUANT}")
    r = client.post(
        "/api/chat",
        json=dict(
            model=MODEL,
            stream=False,
            think=False,
            messages=[dict(role="user", content="Count from 1 to 60, separated by spaces.")],
            options=dict(num_ctx=CONTEXT, num_predict=64, temperature=0, seed=42),
        ),
    )
    r.raise_for_status()
    j = r.json()
    loaded = list(client.get("/api/ps").raise_for_status().json()["models"])
    if not loaded:
        raise PreflightError("model did not load")
    m = loaded[0]
    if m["name"] != MODEL + ":latest" or m.get("digest") != DIGEST:
        raise PreflightError("loaded model tag or digest unverified")
    if m["context_length"] != CONTEXT:
        raise PreflightError(f"context {m['context_length']} != {CONTEXT}")
    resident = m["size_vram"] / m["size"] if m["size"] else 0.0
    tps = j["eval_count"] * 1e9 / j["eval_duration"] if j["eval_duration"] else 0.0
    if require_gpu and resident < MIN_RESIDENT:
        raise PreflightError(
            f"gpu offload {resident:.0%} < {MIN_RESIDENT:.0%} (CPU or partial placement)"
        )
    if tps < min_tps:
        raise PreflightError(f"throughput {tps:.1f} tok/s below floor {min_tps}")
    client.post("/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0))
    return dict(
        model=MODEL,
        digest=DIGEST,
        quantization=quant,
        context=m["context_length"],
        size=m["size"],
        size_vram=m["size_vram"],
        gpu_resident=resident >= MIN_RESIDENT,
        decode_tps=round(tps, 2),
        required_gpu=require_gpu,
    )


def retrying(fn: Callable[[], T], tries: int = 3, pause: float = 2.0) -> T:
    """Bounded retry for transient transport errors only; logic and HTTP-status errors propagate."""
    for attempt in range(tries):
        try:
            return fn()
        except (httpx.TransportError, httpx.TimeoutException):
            if attempt == tries - 1:
                raise
            time.sleep(pause * (attempt + 1))
    raise AssertionError("unreachable")


class Deadline:
    """One wall-clock budget for a whole task; check() before every model call."""

    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.seconds, self.clock, self.start = seconds, clock, clock()

    def check(self) -> None:
        if self.clock() - self.start > self.seconds:
            raise TimeoutError("task_deadline")


def placement_ok(client: httpx.Client) -> bool:
    """Cheap mid-run check that the pinned model is still essentially fully GPU-resident."""
    for m in client.get("/api/ps").raise_for_status().json()["models"]:
        if m["name"] == MODEL + ":latest" and m["size"]:
            return bool(m["size_vram"] / m["size"] >= MIN_RESIDENT)
    return False


def deadline_ask(
    ask: Callable[[str], Row], seconds: float, clock: Callable[[], float] = time.monotonic
) -> Callable[[str], Row]:
    """Wrap a model call so a task cannot exceed its wall-clock budget."""
    start = clock()

    def bounded(prompt: str) -> Row:
        if clock() - start > seconds:
            raise TimeoutError("task_deadline")
        return ask(prompt)

    return bounded


class Progress:
    def __init__(self, total: int, label: str, stream: Any = None) -> None:
        self.total, self.label, self.done = total, label, 0
        self.start = time.monotonic()
        self.stream = stream or sys.stderr

    def tick(self, note: str = "") -> None:
        self.done += 1
        el = time.monotonic() - self.start
        eta = el / self.done * (self.total - self.done)
        print(
            f"[{self.label}] {self.done}/{self.total} elapsed {el:.0f}s eta {eta:.0f}s {note}",
            file=self.stream,
            flush=True,
        )
