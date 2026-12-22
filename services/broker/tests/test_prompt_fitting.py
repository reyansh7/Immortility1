"""Fitting a prompt never drops the current question or the system prompt."""

import json

import httpx
import pytest

from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.contracts import BrokerError, TaskRequest
from immortility_broker.ledger import (
    fit_prompt,
    local_input_reservation,
    prompt_byte_components,
)
from immortility_broker.policy import MODEL
from immortility_broker.providers import LOCAL_CONTEXT_TOKENS, ModelSelection

SYSTEM = "SYSTEM RULES. " * 60


def _call(ident):
    function = {"name": "execute", "arguments": "{}"}
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": ident, "type": "function", "function": function}],
    }


def _result(ident, size):
    return {"role": "tool", "tool_call_id": ident, "content": "r" * size}


def _size(messages):
    return sum(prompt_byte_components({"messages": messages, "tools": [{}]}).values())


def _paired(messages):
    called = [call["id"] for m in messages for call in m.get("tool_calls") or []]
    answered = [m["tool_call_id"] for m in messages if m["role"] == "tool"]
    return called == answered


def test_the_current_question_outlives_the_tool_exchange_after_it():
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "old " * 300},
        {"role": "assistant", "content": "older " * 300},
        {"role": "user", "content": "CURRENT QUESTION"},
        _call("one"),
        _result("one", 3000),
    ]
    fitted = fit_prompt(messages, [{}], 2000)
    assert [m["content"] for m in fitted if m["role"] == "user"] == ["CURRENT QUESTION"]
    assert fitted[0]["content"] == SYSTEM  # the tool text gives way before the rules do
    assert _paired(fitted) and fitted[-1]["role"] == "tool"
    assert _size(fitted) <= 2000


def test_older_tool_exchanges_are_dropped_whole():
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "CURRENT QUESTION"},
        _call("one"),
        _result("one", 2000),
        _call("two"),
        _result("two", 200),
    ]
    fitted = fit_prompt(messages, [{}], 2000)
    assert [m.get("tool_call_id") for m in fitted if m["role"] == "tool"] == ["two"]
    assert _paired(fitted)
    assert fitted[1]["content"] == "CURRENT QUESTION"


def test_a_question_that_cannot_fit_is_an_error_not_a_silent_drop():
    messages = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "q" * 5000},
        _call("one"),
        _result("one", 100),
    ]
    with pytest.raises(BrokerError, match="context_limit"):
        fit_prompt(messages, [{}], 2000)


async def _dispatch(tmp_path, messages):
    """Send one inference request on the local route; return the reply and what was sent on."""
    (tmp_path / "local-model.json").write_text(
        json.dumps({"enabled": True, "model": "immortility-qwen3.5-4b"}), encoding="utf-8"
    )
    sent: list[dict] = []

    def provider(request):
        sent.append(json.loads(request.content))
        usage = {"prompt_tokens": 100, "completion_tokens": 2}
        chunk = {"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}], "usage": usage}
        return httpx.Response(200, text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n")

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(provider))
    settings = Settings(_env_file=None, data_dir=tmp_path, openrouter_api_key="")
    app = create_app(settings, "x" * 40, client=upstream)
    engine = app.state.engine
    session = app.state.store.session()["id"]
    task, _ = app.state.store.create(
        TaskRequest(session_id=session, request_id="long", content="synthetic", cloud_consent=True)
    )
    engine.open_grant(task["task_id"], "standard", 90)
    engine.model_selection = ModelSelection(mode="local_qwen")
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://127.0.0.1"
        ) as client:
            response = await client.post(
                "/inference/v1/chat/completions",
                headers={"Authorization": "Bearer " + engine.inference_key},
                json={"model": MODEL, "messages": messages},
            )
        return response, sent[0] if sent else {}
    finally:
        await upstream.aclose()
        app.state.store.db.close()


async def test_a_local_route_is_fitted_to_the_local_context_window(tmp_path):
    history = []
    for number in range(12):
        history.append({"role": "user", "content": f"turn {number} " + "word " * 200})
        history.append({"role": "assistant", "content": "reply " * 200})
    question = {"role": "user", "content": "CURRENT QUESTION"}
    response, request = await _dispatch(
        tmp_path, [{"role": "system", "content": SYSTEM}, *history, question]
    )
    assert response.status_code == 200, response.text
    messages = request["messages"]
    assert messages[0] == {"role": "system", "content": SYSTEM}
    assert messages[-1] == question
    reserved = local_input_reservation(prompt_byte_components({"messages": messages}))
    assert reserved + request["max_tokens"] <= LOCAL_CONTEXT_TOKENS
    assert request["max_tokens"] >= 256


async def test_the_system_prompt_is_not_cut_to_buy_a_longer_reply(tmp_path):
    # The observed local agent prompt: it fits the window, with less than 500 tokens to reply.
    system, question = "S" * 2853, "q" * 6276
    response, request = await _dispatch(
        tmp_path, [{"role": "system", "content": system}, {"role": "user", "content": question}]
    )
    assert response.status_code == 200, response.text
    assert [m["content"] for m in request["messages"]] == [system, question]
    assert 64 <= request["max_tokens"] < 500
