from typing import Any

import json

import httpx
import pytest

from benchmarks.live import DIGEST, MODEL
from benchmarks.preflight import (
    PreflightError,
    deadline_ask,
    preflight,
    retrying,
)


def server(
    *,
    vram: int = 3_000_000_000,
    size: int = 3_100_000_000,
    ctx: int = 4096,
    quant: str = "Q4_K_M",
    tps: float = 60.0,
    digest: str = DIGEST,
    loaded_first: bool = False,
) -> httpx.Client:
    state = {"ps_calls": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/api/tags":
            return httpx.Response(
                200, json=dict(models=[dict(name=MODEL + ":latest", digest=digest)])
            )
        if p == "/api/show":
            return httpx.Response(200, json=dict(details=dict(quantization_level=quant)))
        if p == "/api/ps":
            state["ps_calls"] += 1
            idle = state["ps_calls"] == 1 and not loaded_first
            models = (
                []
                if idle
                else [
                    dict(
                        name=MODEL + ":latest",
                        size=size,
                        size_vram=vram,
                        context_length=ctx,
                        digest=digest,
                    )
                ]
            )
            return httpx.Response(200, json=dict(models=models))
        if p == "/api/chat":
            body = json.loads(req.content)
            if not body.get("messages"):
                return httpx.Response(200, json={})
            n = 64
            return httpx.Response(
                200,
                json=dict(
                    eval_count=n,
                    eval_duration=int(n / tps * 1e9),
                    prompt_eval_count=9,
                    message=dict(content="x"),
                ),
            )
        return httpx.Response(404)

    return httpx.Client(base_url="http://t", transport=httpx.MockTransport(handler))


def test_healthy_gpu_runtime_passes_and_records_evidence() -> None:
    rec = preflight(server())
    assert rec["gpu_resident"] and rec["quantization"] == "Q4_K_M" and rec["context"] == 4096
    assert rec["digest"] == DIGEST and rec["decode_tps"] >= 59


@pytest.mark.parametrize(
    ("kw", "needle"),
    [
        (dict(vram=0), "gpu"),
        (dict(vram=1_000_000_000), "gpu"),
        (dict(tps=8.0), "throughput"),
        (dict(ctx=8192), "context"),
        (dict(quant="Q8_0"), "quantization"),
        (dict(digest="x"), "unverified"),
        (dict(loaded_first=True), "idle"),
    ],
)
def test_preflight_fails_fast_on_each_violation(kw: dict[str, Any], needle: str) -> None:
    with pytest.raises(PreflightError, match=needle):
        preflight(server(**kw))


def test_cpu_only_requires_explicit_opt_in_and_is_labelled() -> None:
    rec = preflight(server(vram=0, tps=8.0), require_gpu=False, min_tps=1.0)
    assert rec["gpu_resident"] is False


def test_retrying_is_bounded_and_only_for_transport_errors() -> None:
    calls: list[int] = []

    def flaky() -> int:
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ReadTimeout("t")
        return 7

    assert retrying(flaky, tries=3, pause=0) == 7
    with pytest.raises(httpx.ReadTimeout):
        retrying(lambda: (_ for _ in ()).throw(httpx.ReadTimeout("t")), tries=2, pause=0)
    with pytest.raises(KeyError):
        retrying(lambda: {"a": 1}["x"], tries=3, pause=0)


def test_deadline_ask_aborts_after_budget() -> None:
    t = [0.0]
    ask = deadline_ask(lambda p: dict(text=p), seconds=10, clock=lambda: t[0])
    assert ask("a")["text"] == "a"
    t[0] = 11.0
    with pytest.raises(TimeoutError):
        ask("b")
