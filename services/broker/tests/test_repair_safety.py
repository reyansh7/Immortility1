"""A repair runs project code only when turned on, and a failed one leaves no patch behind."""

import threading
import time

from fastapi.testclient import TestClient

import immortility_broker.workspace as workspace
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.process_owner import process_identity
from test_workspace import AUTH, TOKEN

BROKEN = b"def add(a, b):\r\n    return a - b\r\n"
FIXED = "def add(a, b):\n    return a + b\n"
# Fails quickly on the broken file; hangs once the patch is in. Each run leaves its PID.
HANGING = """import os, time, unittest
from calc import add
with open("runs.log", "a") as log:
    log.write(str(os.getpid()) + "\\n")
class T(unittest.TestCase):
    def test_add(self):
        if add(1, 2) == 3:
            time.sleep(60)
        self.assertEqual(add(1, 2), 3)
"""


def _repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "calc.py").write_bytes(BROKEN)
    (root / "test_calc.py").write_text(HANGING, encoding="utf-8")
    return root


def _settings(tmp_path, root, **options):
    return Settings(
        _env_file=None,
        data_dir=tmp_path / "state",
        workspace_root=root,
        workspace_tools_enabled=True,
        openrouter_api_key="",
        **options,
    )


def _propose(client):
    session = client.post("/v1/sessions", headers=AUTH).json()["id"]
    return client.post(
        "/v1/repairs",
        headers=AUTH,
        json={
            "session_id": session,
            "request_id": "safe-1",
            "path": "calc.py",
            "test_path": "test_calc.py",
            "content": FIXED,
            "write_consent": True,
        },
    )


def _approve(client, task_id):
    return client.post(f"/v1/tasks/{task_id}/approval", headers=AUTH, json={"decision": "approve"})


def _runs(root):
    log = root / "runs.log"
    return log.read_text().split() if log.exists() else []


def test_repair_runs_no_project_code_by_default(tmp_path):
    root = _repo(tmp_path)
    settings = _settings(tmp_path, root)
    assert settings.repair_tests_enabled is False
    with TestClient(create_app(settings, TOKEN)) as client:
        refused = _propose(client)
    assert refused.status_code == 403, refused.text
    assert refused.json()["error"]["code"] == "tool_denied"
    assert _runs(root) == []
    assert (root / "calc.py").read_bytes() == BROKEN


def test_turning_repair_off_stops_a_pending_approval(tmp_path):
    root = _repo(tmp_path)
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        settings.repair_tests_enabled = False
        refused = _approve(client, task_id)
    assert refused.status_code == 403, refused.text
    assert len(_runs(root)) == 1  # the proposal only
    assert (root / "calc.py").read_bytes() == BROKEN


def test_a_timed_out_verification_restores_the_previous_bytes(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        # Shortened only now, so a slow interpreter start cannot time out the proposal.
        monkeypatch.setattr(workspace, "TEST_TIMEOUT_S", 3)
        done = _approve(client, task_id).json()
    assert done["status"] == "failed", done
    assert done["error"]["code"] == "timeout"
    assert (root / "calc.py").read_bytes() == BROKEN


def test_the_broker_stays_responsive_and_cancel_restores(tmp_path):
    root = _repo(tmp_path)
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    replies: list = []
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        approving = threading.Thread(target=lambda: replies.append(_approve(client, task_id)))
        approving.start()
        deadline = time.monotonic() + 8
        while len(_runs(root)) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert len(_runs(root)) == 2, "verification never started"
        started = time.monotonic()
        client.post(f"/v1/tasks/{task_id}/cancel", headers=AUTH).raise_for_status()
        assert time.monotonic() - started < 6
        approving.join(20)
        status = client.get(f"/v1/tasks/{task_id}", headers=AUTH).json()["status"]
    assert status == "cancelled"
    assert (root / "calc.py").read_bytes() == BROKEN
    assert process_identity(int(_runs(root)[-1])) is None  # the test process was killed


def test_a_restore_never_overwrites_an_edit_made_during_verification(tmp_path):
    root = _repo(tmp_path)
    (root / "test_calc.py").write_text(
        """import pathlib, unittest
from calc import add
class T(unittest.TestCase):
    def test_add(self):
        if add(1, 2) == 3:
            pathlib.Path("calc.py").write_text("# edited meanwhile")
            self.fail()
        self.assertEqual(add(1, 2), 3)
""",
        encoding="utf-8",
    )
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        done = _approve(client, task_id).json()
    assert done["status"] == "failed", done
    assert done["error"]["code"] == "restore_failed"
    assert (root / "calc.py").read_text() == "# edited meanwhile"
