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
    zero_eval: bool = False,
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
            if zero_eval:
                return httpx.Response(
                    200, json=dict(eval_count=0, eval_duration=0, message=dict(content=""))
                )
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


def test_missing_digest_or_foreign_tag_in_ps_is_rejected() -> None:
    import httpx as _h

    def handler(req: _h.Request) -> _h.Response:
        p = req.url.path
        if p == "/api/tags":
            return _h.Response(200, json=dict(models=[dict(name=MODEL + ":latest", digest=DIGEST)]))
        if p == "/api/show":
            return _h.Response(200, json=dict(details=dict(quantization_level="Q4_K_M")))
        if p == "/api/ps":
            first = not hasattr(handler, "seen")
            handler.seen = True  # type: ignore[attr-defined]
            m = (
                []
                if first
                else [dict(name=MODEL + "-evil:latest", size=1, size_vram=1, context_length=4096)]
            )
            return _h.Response(200, json=dict(models=m))
        return _h.Response(
            200, json=dict(eval_count=64, eval_duration=int(1e9), message=dict(content="x"))
        )

    with pytest.raises(PreflightError, match="load|digest|tag"):
        preflight(_h.Client(base_url="http://t", transport=_h.MockTransport(handler)))


def test_zero_eval_duration_is_a_preflight_error_not_a_crash() -> None:
    with pytest.raises(PreflightError, match="throughput"):
        preflight(server(zero_eval=True))


def test_deadline_is_one_budget_per_task_not_per_call() -> None:
    from benchmarks.preflight import Deadline

    t = [0.0]
    d = Deadline(10, clock=lambda: t[0])
    d.check()
    t[0] = 6.0
    d.check()
    t[0] = 11.0
    with pytest.raises(TimeoutError):
        d.check()
