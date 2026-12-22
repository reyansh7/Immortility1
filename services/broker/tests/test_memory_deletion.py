"""Deleted, revoked, replaced and forgotten memory must not return through a second copy."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.store import Store

TOKEN = "test-session-credential-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
FACT = "I prefer turquoise dashboards"


class Recorder:
    def __init__(self):
        self.prompts: list[str] = []

    async def run(self, content, history):
        self.prompts.append(content + json.dumps(history))
        yield "Noted."

    async def stop(self):
        pass


def _app(tmp_path, recorder=None, memory=True):
    (tmp_path / "memory-v1.json").write_text(json.dumps({"enabled": memory}), encoding="utf-8")
    settings = Settings(_env_file=None, data_dir=tmp_path, openrouter_api_key="")
    return create_app(settings, TOKEN, factory=lambda: recorder or Recorder())


def _confirm(client, text=FACT):
    body = {"kind": "preference", "scope": "user", "text": text, "confirmed": True}
    return client.post("/v1/memory/facts", headers=AUTH, json=body).json()


def _facts(client):
    body = {"query": "turquoise amber dashboards", "project_id": ""}
    found = client.post("/v1/memory/facts/search", headers=AUTH, json=body).json()
    return [item["body"] for item in found["matches"]]


def _items(client):
    items = client.get("/v1/memory/items", headers=AUTH).json()["items"]
    return [item for item in items if item["status"] == "active"]


def _bodies(client):
    return " | ".join(item["body"] for item in _items(client))


def _ask(client, session, text, request_id):
    body = {"session_id": session, "request_id": request_id, "content": text, "cloud_consent": True}
    task_id = client.post("/v1/tasks", headers=AUTH, json=body).json()["task_id"]
    for _ in range(300):
        task = client.get(f"/v1/tasks/{task_id}", headers=AUTH).json()
        if task["status"] in {"succeeded", "failed", "cancelled", "blocked", "disconnected"}:
            assert task["status"] == "succeeded", task
            return task
        time.sleep(0.01)
    pytest.fail("task did not settle")


def _delete_fact_item(client):
    (item,) = [
        item
        for item in _items(client)
        if "turquoise" in item["body"] and item["category"] != "episodic"
    ]
    client.post(f"/v1/memory/items/{item['id']}/delete", headers=AUTH)


def _legacy_only(tmp_path):
    store = Store(tmp_path / "state.sqlite3")
    fact = store.confirm_fact("user", "", "preference", FACT)
    store.db.close()
    return fact


def test_deleting_an_imported_fact_removes_the_legacy_copy_for_good(tmp_path):
    _legacy_only(tmp_path)
    with TestClient(_app(tmp_path)) as client:
        assert FACT in _facts(client)
        _delete_fact_item(client)
        assert _facts(client) == []
    with TestClient(_app(tmp_path)) as client:
        assert "turquoise" not in _bodies(client)
        assert _facts(client) == []


def test_import_that_merged_with_a_chat_statement_is_still_linked(tmp_path):
    said = "turquoise dashboards with large readable numbers and compact spacing suit me"
    with TestClient(_app(tmp_path)) as client:
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        _ask(client, session, "Remember that " + said, "a1")
    # Similar enough to merge on import, different enough that text alone would not match it.
    store = Store(tmp_path / "state.sqlite3")
    store.confirm_fact("user", "", "decision", said + " well")
    store.db.close()
    with TestClient(_app(tmp_path)) as client:
        _delete_fact_item(client)
        assert _facts(client) == []
    with TestClient(_app(tmp_path)) as client:
        assert "turquoise" not in _bodies(client)


def test_revoking_a_legacy_fact_removes_the_imported_copy(tmp_path):
    fact = _legacy_only(tmp_path)
    with TestClient(_app(tmp_path)) as client:
        client.post(
            "/v1/memory/facts/revoke", headers=AUTH, json={"id": fact["id"], "confirmed": True}
        ).raise_for_status()
        assert "turquoise" not in _bodies(client)


def test_revocation_made_while_memory_was_off_is_applied_later(tmp_path):
    fact = _legacy_only(tmp_path)
    with TestClient(_app(tmp_path)) as client:
        assert "turquoise" in _bodies(client)
    with TestClient(_app(tmp_path, memory=False)) as client:
        client.post(
            "/v1/memory/facts/revoke", headers=AUTH, json={"id": fact["id"], "confirmed": True}
        ).raise_for_status()
    with TestClient(_app(tmp_path)) as client:
        assert "turquoise" not in _bodies(client)


def test_correcting_a_legacy_fact_replaces_the_imported_copy(tmp_path):
    fact = _legacy_only(tmp_path)
    with TestClient(_app(tmp_path)) as client:
        body = {"id": fact["id"], "text": "I prefer amber dashboards", "confirmed": True}
        client.post("/v1/memory/facts/correct", headers=AUTH, json=body).raise_for_status()
        assert "turquoise" not in _bodies(client) and "amber" in _bodies(client)


def test_correcting_memory_retires_the_legacy_value(tmp_path):
    _legacy_only(tmp_path)
    with TestClient(_app(tmp_path)) as client:
        (item,) = _items(client)
        client.post(
            f"/v1/memory/items/{item['id']}/correct",
            headers=AUTH,
            json={"text": "I prefer amber dashboards"},
        ).raise_for_status()
        assert FACT not in _facts(client)
    with TestClient(_app(tmp_path)) as client:
        assert "turquoise" not in _bodies(client) and "amber" in _bodies(client)
        assert FACT not in _facts(client)


@pytest.mark.parametrize("confirmed_fact", [False, True])
def test_a_forget_turn_leaves_no_copy_behind(tmp_path, confirmed_fact):
    recorder = Recorder()
    with TestClient(_app(tmp_path, recorder)) as client:
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        if confirmed_fact:
            _confirm(client)
        else:
            _ask(client, session, "Remember that " + FACT, "f0")
        _ask(client, session, "Forget that " + FACT, "f1")
        assert "turquoise" not in _bodies(client)
        assert _facts(client) == []
        _ask(client, session, "Which dashboards do I like?", "f2")
        store = client.app.state.engine.store
        assert not [
            hit
            for hit in store.recall(session, "turquoise dashboards")
            if "turquoise" in hit["body"]
        ]
    assert "turquoise" not in recorder.prompts[-1]


def test_forgetting_something_unknown_does_not_record_it(tmp_path):
    recorder = Recorder()
    with TestClient(_app(tmp_path, recorder)) as client:
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        _ask(client, session, "Forget that my locker code word is heliotrope", "u1")
        assert "heliotrope" not in _bodies(client)
        _ask(client, session, "What did I just say about heliotrope?", "u2")
    assert recorder.prompts[-1].count("heliotrope") == 1
