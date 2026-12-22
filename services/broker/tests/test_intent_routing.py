"""Keywords inside other words, or without intent, must not widen a turn's authority."""

import pytest
from fastapi.testclient import TestClient

from immortility_broker import project_inspection as projects
from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.routing import classify, wants_edit

TOKEN = "test-session-credential-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.mark.parametrize(
    "content",
    [
        "Write a short report about the weather",
        "I am so excited about the holiday",
        "List some renewable resources",
        "Can you dispatch this message later?",
        "Show me a preview",
        "Add a prefix the user can see",
        "What is a repository?",
        "How do I apply the chain rule here?",
        "What is an open source license?",
    ],
)
def test_ordinary_words_do_not_start_specialists_or_edits(content):
    assert not wants_edit(content)
    assert classify(content).roles == ()


@pytest.mark.parametrize(
    "content,role",
    [
        ("Fix the bug in calc.py", "coding"),
        ("There are bugs in the parser", "coding"),
        ("Help me debug this", "coding"),
        ("Refactoring the loader is overdue", "coding"),
        ("Why does pytest fail here?", "coding"),
        ("Here is the traceback", "coding"),
        ("Please patch the config loader", "coding"),
        ("Update the readme in this repo", "coding"),
        ("Add a test to the repository", "coding"),
        ("Apply the suggested change", "coding"),
        ("Compare these two libraries", "research"),
        ("Comparing sources on this", "research"),
        ("She cited the documentation", "research"),
        ("Research the topic", "research"),
        ("Review this paragraph", "review"),
        ("Please verify the result", "review"),
    ],
)
def test_real_requests_keep_their_route(content, role):
    assert role in classify(content).roles


@pytest.mark.parametrize(
    "content",
    [
        "Tell me about Gothic architecture",
        "What is a repository?",
        "Explain the architecture of the Parthenon",
        "Where do the entry points of the maze lie?",
        "The inspector will inspect the bridge",
    ],
)
def test_general_questions_are_not_project_inspection(content):
    assert not projects.inspection_requested(content)


@pytest.mark.parametrize(
    "content",
    [
        "Inspect this project and explain its architecture",
        "Explain the architecture of my app",
        "Find the entry points in this codebase",
        "Inspect the repository",
        "What does our codebase do?",
    ],
)
def test_project_questions_still_request_inspection(content):
    assert projects.inspection_requested(content)


def _admitted(tmp_path, content):
    settings = Settings(
        _env_file=None, data_dir=tmp_path, local_tools_enabled=True, openrouter_api_key=""
    )
    with TestClient(create_app(settings, TOKEN)) as client:
        session = client.post("/v1/sessions", headers=AUTH).json()["id"]
        task = client.post(
            "/v1/tasks",
            headers=AUTH,
            json={
                "session_id": session,
                "request_id": "intent-1",
                "content": content,
                "cloud_consent": True,
            },
        ).json()
    return task["input"].get("allowed_capabilities", [])


@pytest.mark.parametrize(
    "content",
    [
        "Who ruled in the time of Shakespeare?",
        "What is the time complexity of quicksort?",
        "What time did the Roman empire fall?",
        "Give me time to think",
        "Describe how a mechanical clock works",
    ],
)
def test_mentioning_time_does_not_grant_the_clock(tmp_path, content):
    assert _admitted(tmp_path, content) == []


@pytest.mark.parametrize(
    "content",
    [
        "Hey, what time is it in UTC?",
        "What's the current time, roughly?",
        "Please check the time",
        "Tell me the local time",
        "I need the current time for a log entry",
        "What does the clock say?",
    ],
)
def test_asking_for_the_time_still_grants_the_clock(tmp_path, content):
    assert _admitted(tmp_path, content) == ["clock.now.v1"]
