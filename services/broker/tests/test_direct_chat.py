"""DirectChat must not report a cut-off reply as complete, or proxy local traffic."""

import asyncio
import json

import httpx
import pytest

import immortility_broker.direct_chat as direct_chat
from immortility_broker.contracts import BrokerError
from immortility_broker.providers import ModelSelection, Requirements

from test_m2_local_model import registry


def _event(**chunk):
    return "data: " + json.dumps(chunk) + "\n\n"


def _text(value, finish=None):
    return _event(choices=[{"delta": {"content": value}, "finish_reason": finish}])


USAGE = _event(choices=[], usage={"prompt_tokens": 40, "completion_tokens": 500})
DONE = "data: [DONE]\n\n"


def _chat(tmp_path, monkeypatch, body, seen=None):
    reg, settings = registry(tmp_path)
    offer = reg.choose(ModelSelection(mode="local_qwen"), Requirements())
    real = httpx.AsyncClient

    def client(**options):
        if seen is not None:
            seen.update(options)
        return real(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text=body)),
            **options,
        )

    monkeypatch.setattr(direct_chat.httpx, "AsyncClient", client)
    return direct_chat.DirectChat(settings, offer)


def _run(chat):
    parts: list[str] = []

    async def collect():
        async for part in chat.run("hello", []):
            parts.append(part)

    asyncio.run(collect())
    return parts


def test_length_limited_reply_is_an_error_after_text_and_usage(tmp_path, monkeypatch):
    chat = _chat(tmp_path, monkeypatch, _text("Half an", "length") + USAGE + DONE)
    parts: list[str] = []

    async def collect():
        async for part in chat.run("hello", []):
            parts.append(part)

    with pytest.raises(BrokerError) as caught:
        asyncio.run(collect())
    assert caught.value.code == "output_limit"
    assert parts == ["Half an"]
    # The usage event follows the finish event; the ledger still needs it.
    assert chat.usage == {"prompt_tokens": 40, "completion_tokens": 500}


def test_stream_without_completion_marker_is_an_error(tmp_path, monkeypatch):
    chat = _chat(tmp_path, monkeypatch, _text("Half an"))
    with pytest.raises(BrokerError) as caught:
        _run(chat)
    assert caught.value.code == "provider_stream_failed"


def test_complete_reply_is_not_an_error(tmp_path, monkeypatch):
    chat = _chat(tmp_path, monkeypatch, _text("Hi.", "stop") + USAGE + DONE)
    assert _run(chat) == ["Hi."]


def test_user_stop_is_not_reported_as_truncation(tmp_path, monkeypatch):
    chat = _chat(tmp_path, monkeypatch, _text("Hi.") + DONE)
    asyncio.run(chat.stop())
    assert _run(chat) == []


def test_local_requests_ignore_proxy_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:9")
    seen: dict = {}
    _run(_chat(tmp_path, monkeypatch, _text("Hi.", "stop") + DONE, seen))
    assert seen["trust_env"] is False
