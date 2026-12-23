"""A repair runs project code only when turned on, and a failed one leaves no patch behind."""

import asyncio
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


def _rewrites(root, how):
    """A test that fails on the broken file and, once patched, changes it and then `how`."""
    (root / "test_calc.py").write_text(
        f"""import pathlib, time, unittest
from calc import add
class T(unittest.TestCase):
    def test_add(self):
        if add(1, 2) == 3:
            {how}
        self.assertEqual(add(1, 2), 3)
""",
        encoding="utf-8",
    )


def test_cancel_still_reports_a_file_that_could_not_be_restored(tmp_path):
    root = _repo(tmp_path)
    _rewrites(
        root,
        'pathlib.Path("calc.py").write_text("# edited meanwhile"); '
        'pathlib.Path("edited").write_text("y"); time.sleep(60)',
    )
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    replies: list = []
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        approving = threading.Thread(target=lambda: replies.append(_approve(client, task_id)))
        approving.start()
        deadline = time.monotonic() + 8
        while not (root / "edited").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        client.post(f"/v1/tasks/{task_id}/cancel", headers=AUTH).raise_for_status()
        approving.join(20)
        done = client.get(f"/v1/tasks/{task_id}", headers=AUTH).json()
    assert done["status"] == "failed", done
    assert done["error"]["code"] == "restore_failed"
    assert (root / "calc.py").read_text() == "# edited meanwhile"


def test_a_file_left_unreadable_by_the_test_is_reported_as_not_restored(tmp_path):
    root = _repo(tmp_path)
    _rewrites(root, 'pathlib.Path("calc.py").write_bytes(bytes([255, 254, 0])); self.fail()')
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    with TestClient(create_app(settings, TOKEN)) as client:
        task_id = _propose(client).json()["task_id"]
        done = _approve(client, task_id).json()
    assert done["status"] == "failed", done
    assert done["error"]["code"] == "restore_failed"


def test_stop_ends_the_test_run_for_a_proposal_and_proposes_nothing(tmp_path):
    root = _repo(tmp_path)
    (root / "test_calc.py").write_text(
        """import os, time, unittest
with open("runs.log", "a") as log:
    log.write(str(os.getpid()) + "\\n")
class T(unittest.TestCase):
    def test_add(self):
        time.sleep(12)
        self.fail()
""",
        encoding="utf-8",
    )
    settings = _settings(tmp_path, root, repair_tests_enabled=True)
    replies: list = []
    with TestClient(create_app(settings, TOKEN)) as client:
        proposing = threading.Thread(target=lambda: replies.append(_propose(client)))
        proposing.start()
        deadline = time.monotonic() + 8
        while not _runs(root) and time.monotonic() < deadline:
            time.sleep(0.05)
        started = time.monotonic()
        client.post("/v1/stop", headers=AUTH).raise_for_status()
        assert time.monotonic() - started < 6
        assert process_identity(int(_runs(root)[-1])) is None  # dead before Stop returns
        proposing.join(20)
    assert replies[0].status_code == 409, replies[0].text
    assert "task_id" not in replies[0].json()


def test_shutdown_ends_a_proposal_test_too(tmp_path):
    app = create_app(_settings(tmp_path, _repo(tmp_path), repair_tests_enabled=True), TOKEN)

    async def shut_down_while_testing():
        engine = app.state.engine
        running = engine.repair_test = asyncio.create_task(asyncio.sleep(60))
        await engine.shutdown()
        return running.cancelled(), engine.repair_test

    assert asyncio.run(shut_down_while_testing()) == (True, None)
