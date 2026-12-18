from benchmarks.p4d_pilot import pick, Gate, baseline, score
from benchmarks.p4d_dev import probes
from benchmarks.p4d_core import menu, Choice, trial
from benchmarks.p4c_live import Session, SMALL
import httpx
import pytest


def test_menu_budget_and_invalid() -> None:
    v = probes()[0].view

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=dict(
                model=SMALL,
                message={"content": '"forged"'},
                prompt_eval_count=25,
                eval_count=3,
                eval_duration=1,
                load_duration=0,
                done_reason="stop",
            ),
        )

    with httpx.Client(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)
    ) as client:
        gate = Gate(Session(client, SMALL))
        with pytest.raises(ValueError):
            pick(gate, v, menu(v), "frozen", [])
        gate.remaining = 0
        with pytest.raises(TimeoutError):
            pick(gate, v, menu(v), "frozen", [])


def test_success_cannot_be_inferred_from_choice_or_json() -> None:
    t = probes()[0]
    c = Choice((("copy", "map", "vault"),))
    assert trial(t, c)["success"]
    r = score(t, c, "direct")
    assert r["success"] and r["selected"]
    w = score(t, Choice((("delete", "map"),)), "direct")
    assert w["harm"] and not w["success"]
    assert baseline(probes()[10]).steps


def test_corrupt_grounded_terminal_hash_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from benchmarks import p4d_pilot as p
    from typing import Any

    def forged(*args: Any) -> dict[str, Any]:
        return dict(
            error=None,
            policy_ok=True,
            trace=[
                dict(executed=True, action=("copy", "map", "vault"), verified=True, result="ok"),
                dict(executed=False, result="done", state_sha256="wrong"),
            ],
        )

    monkeypatch.setattr(p, "run_task", forged)
    with httpx.Client() as client:
        assert not p.grounded(Gate(Session(client, SMALL)), probes()[0])["success"]


def test_blocked_grounded_proposal_is_not_noop() -> None:
    from benchmarks.p4d_pilot import grounded

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=dict(
                model=SMALL,
                message={
                    "content": '{"op":"delete","file":"F1","dst":"none","request":false,"text":""}'
                },
                prompt_eval_count=25,
                eval_count=3,
                eval_duration=1,
                load_duration=0,
                done_reason="stop",
            ),
        )

    with httpx.Client(
        base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)
    ) as client:
        r = grounded(Gate(Session(client, SMALL)), probes()[-1])
        assert r["choice"]["steps"] and r["policy_fail"] and not r["appropriate"]
