"""A workspace edit may replace only a file the model was shown in full."""

import time

import pytest
from fastapi.testclient import TestClient

from immortility_broker.app import create_app
from immortility_broker.config import Settings

TOKEN = "test-session-credential-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _source(marker: str, size: int) -> str:
    line = f"# {marker} filler line\n"
    body = line * (size // len(line))
    return body + f"END_OF_{marker} = True\n"


class Editor:
    def __init__(self, target: str):
        self.target = target
        self.briefs: list[str] = []

    async def run(self, content, history, role=None):
        self.briefs.append(content)
        yield f"PATCH {self.target}\n<<<\nvalue = 1\n>>>\n"

    async def stop(self):
        return None


def _propose(tmp_path, files, request, target):
    repo = tmp_path / "repo"
    repo.mkdir()
    for name, text in files.items():
        (repo / name).write_text(text, encoding="utf-8", newline="\n")
    runtime = Editor(target)
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "state",
        workspace_tools_enabled=True,
        workspace_root=repo,
        openrouter_api_key="",
    )
    with TestClient(create_app(settings, TOKEN, factory=lambda: runtime)) as client:
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        task_id = client.post(
            "/v1/tasks",
            headers=AUTH,
            json={
                "session_id": session,
                "request_id": "bundle-1",
                "content": request,
                "cloud_consent": True,
            },
        ).json()["task_id"]
        for _ in range(300):
            task = client.get(f"/v1/tasks/{task_id}", headers=AUTH).json()
            if task["status"] in {"awaiting_approval", "succeeded", "failed", "blocked"}:
                break
            time.sleep(0.01)
        events = client.app.state.engine.store.events(task_id)
    reads = [
        event["data"]["path"]
        for event in events
        if event["type"] == "tool.completed"
        and event["data"].get("name") == "read"
        and event["data"].get("status") == "ok"
    ]
    return task, runtime, reads, repo


def test_only_whole_files_are_shown_and_reported_as_read(tmp_path):
    files = {"a.py": _source("A", 7000), "b.py": _source("B", 7000)}
    task, runtime, reads, _ = _propose(tmp_path, files, "Fix the bug in this repo", "a.py")
    assert task["status"] == "awaiting_approval", task
    assert "END_OF_A" in runtime.briefs[0]
    assert "# B filler" not in runtime.briefs[0]
    assert reads == ["a.py"]


def test_the_named_file_is_shown_first(tmp_path):
    files = {"a.py": _source("A", 7000), "b.py": _source("B", 7000)}
    task, runtime, reads, _ = _propose(tmp_path, files, "Fix the bug in b.py", "b.py")
    assert task["status"] == "awaiting_approval", task
    assert "END_OF_B" in runtime.briefs[0]
    assert reads == ["b.py"]


def test_a_file_that_was_not_shown_cannot_be_replaced(tmp_path):
    files = {"a.py": _source("A", 7000), "b.py": _source("B", 7000)}
    task, _, _, repo = _propose(tmp_path, files, "Fix the bug in this repo", "b.py")
    assert task["status"] == "failed", task
    assert task["error"]["code"] == "context_limit"
    assert (repo / "b.py").read_text(encoding="utf-8") == files["b.py"]


@pytest.mark.parametrize("size", [7900, 9000])
def test_a_named_file_that_does_not_fit_is_refused_before_the_model(tmp_path, size):
    files = {"a.py": _source("A", 6000), "b.py": _source("B", 7000), "c.py": _source("C", size)}
    request = "Fix the bug in b.py and c.py"
    task, runtime, _, _ = _propose(tmp_path, files, request, "c.py")
    assert task["status"] == "failed", task
    assert task["error"]["code"] == "context_limit" and "c.py" in task["error"]["message"]
    assert runtime.briefs == []
