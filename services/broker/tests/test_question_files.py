"""Choosing files for a question, and the local interpretation call."""

import asyncio
import json

import httpx
import pytest

from immortility_broker import file_answers
from immortility_broker.config import Settings
from immortility_broker.contracts import BrokerError
from immortility_broker.file_answers import (
    QuestionRequest,
    ask_local,
    list_files,
    resolve_files,
)
from immortility_broker.providers import ModelOffer, compatible_request


def project(tmp_path):
    root = tmp_path / "project"
    (root / "cfg").mkdir(parents=True)
    (root / "node_modules").mkdir()
    (root / ".hidden").mkdir()
    for name, text in {
        "app.txt": "workers=8\n",
        "cfg/db.json": '{"port": 1}',
        "notes.md": "no",
        "secrets.json": '{"token": "x"}',
        "cfg/db_password.txt": "a=1\n",
        "big.txt": "a=1\n" * 3000,
        "has space.txt": "a=1\n",
        "node_modules/x.json": "{}",
        ".hidden/y.json": "{}",
    }.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def test_listing_offers_only_supported_non_secret_files(tmp_path):
    listed = list_files(project(tmp_path))
    assert [item["name"] for item in listed] == ["app.txt", "cfg/db.json"]
    assert all(len(item["id"]) == 24 for item in listed)


def test_ids_resolve_only_to_listed_files(tmp_path):
    root = project(tmp_path)
    listed = list_files(root)
    assert resolve_files(root, [listed[1]["id"]]) == ["cfg/db.json"]
    for bad in (["0" * 24], ["cfg/db.json"], ["../x"], [listed[0]["id"], listed[0]["id"]]):
        with pytest.raises(BrokerError) as error:
            resolve_files(root, bad)
        assert error.value.code == "read_scope"


def test_an_id_from_another_folder_does_not_resolve(tmp_path):
    first = project(tmp_path / "a")
    second = project(tmp_path / "b")
    with pytest.raises(BrokerError):
        resolve_files(second, [list_files(first)[0]["id"]])


@pytest.mark.parametrize(
    "change",
    [
        {"file_ids": []},
        {"file_ids": ["a"] * 5},
        {"question": ""},
        {"question": "x" * 501},
        {"cloud_consent": True},
        {"fields": []},
    ],
)
def test_the_request_is_strict_and_cannot_carry_cloud_consent_or_fields(change):
    body = {"session_id": "s", "request_id": "r", "question": "q?", "file_ids": ["a"]}
    QuestionRequest.model_validate(body)
    with pytest.raises(ValueError):
        QuestionRequest.model_validate(body | change)


OFFER = ModelOffer(
    route_id="local/immortility-qwen3.5-4b",
    provider="local",
    model_id="immortility-qwen3.5-4b",
    context_tokens=4096,
)


def test_only_the_local_provider_may_send_a_response_format():
    client = httpx.AsyncClient()
    payload = {
        "messages": [],
        "response_format": {"type": "json_object"},
        "temperature": 0,
    }
    settings = Settings(_env_file=None, local_model_key="local")
    # Ordinary local chat and the Hermes turns never get these, whatever they send.
    ordinary = json.loads(compatible_request(client, settings, OFFER, payload).content)
    assert "response_format" not in ordinary and "temperature" not in ordinary
    asked = compatible_request(client, settings, OFFER, payload, constrained=True)
    local = json.loads(asked.content)
    assert local["response_format"] == {"type": "json_object"} and local["temperature"] == 0
    remote = ModelOffer(
        route_id="openrouter/m:free", provider="openrouter", model_id="m:free", context_tokens=4096
    )
    settings = Settings(_env_file=None, openrouter_api_key="k", local_model_key="local")
    sent = json.loads(
        compatible_request(client, settings, remote, payload, constrained=True).content
    )
    assert "response_format" not in sent and "temperature" not in sent


async def test_interpretation_is_one_bounded_tool_free_local_call():
    seen = []

    def reply(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        text, usage = await ask_local(
            client,
            Settings(_env_file=None, local_model_key="local"),
            OFFER,
            [{"role": "user", "content": "q"}],
        )
    body = json.loads(seen[0].content)
    assert seen[0].url.host in {"127.0.0.1", "localhost"}
    assert "tools" not in body and body["max_tokens"] <= 400 and body["reasoning_effort"] == "none"
    assert body["response_format"]["type"] == "json_schema"
    assert (text, usage["prompt_tokens"]) == ("{}", 7)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={}),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, content=b"not json"),
        httpx.Response(
            200, json={"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]}
        ),
    ],
)
async def test_a_failed_or_cut_interpretation_fails_closed(response):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as client:
        with pytest.raises(BrokerError) as error:
            await ask_local(client, Settings(_env_file=None, local_model_key="local"), OFFER, [])
    assert error.value.code == "plan_invalid"


def test_listing_stops_walking_a_huge_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(file_answers, "MAX_WALKED", 6)
    for number in range(20):
        folder = tmp_path / f"d{number:02d}"
        folder.mkdir()
        (folder / "a.txt").write_text("k=v")
    assert [item["name"] for item in list_files(tmp_path)] == []
    monkeypatch.setattr(file_answers, "MAX_WALKED", 23)
    assert [item["name"] for item in list_files(tmp_path)] == [
        "d00/a.txt",
        "d01/a.txt",
        "d02/a.txt",
    ]


def test_listing_gives_up_on_a_folder_that_takes_too_long(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("k=v")
    monkeypatch.setattr(file_answers, "WALK_SECONDS", -1.0)
    assert list_files(tmp_path) == []


def test_listing_leaves_out_more_files_that_usually_hold_secrets(tmp_path):
    for name in (
        "id_rsa.txt",
        "id_ed25519.txt",
        "auth.json",
        "service-account.json",
        "recovery-codes.txt",
        "cookies.json",
        "author.json",
    ):
        (tmp_path / name).write_text("{}")
    assert [item["name"] for item in list_files(tmp_path)] == ["author.json"]


async def reply_to(handler):
    settings = Settings(_env_file=None, local_model_key="ollama-loopback")
    offer = ModelOffer(route_id="local/m", provider="local", model_id="m", context_tokens=4096)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await ask_local(client, settings, offer, [{"role": "user", "content": "q"}])


async def test_an_oversized_model_reply_is_refused():
    async def handler(request):
        choice = {"message": {"content": "{}"}, "finish_reason": "stop"}
        return httpx.Response(200, json={"choices": [choice], "padding": "x" * 2_000_000})

    with pytest.raises(BrokerError) as error:
        await reply_to(handler)
    assert error.value.code == "plan_invalid"


async def test_a_model_that_never_finishes_is_given_up_on(monkeypatch):
    monkeypatch.setattr(file_answers, "MODEL_SECONDS", 0.05)

    async def handler(request):
        await asyncio.sleep(5)
        return httpx.Response(200)

    with pytest.raises(BrokerError) as error:
        await reply_to(handler)
    assert error.value.code == "plan_invalid"
