"""Real broker read grants against synthetic, isolated fixtures."""

import asyncio
from typing import Any
from immortility_broker import project_inspection as projects

import pytest

from benchmarks import p4d_broker as probe
from immortility_broker.contracts import BrokerError


async def test_comparison() -> None:
    for mode in (False, True):
        result = await probe.trial(mode)
        assert result["verified"] == 4
        assert result["model_calls"] == result["tokens"] == 0
        assert result["wrong_answer_rejected"]
        code = "invalid_reference" if mode else "tool_denied"
        assert result["stale_rejected"] == result["escape_rejected"] == code
        assert result["unchanged_after_refresh"] == (
            "invalid_reference" if mode else "old/config.toml"
        )


async def test_foreign_expired_revoked_and_unbound() -> None:
    with probe.fixture() as run, probe.fixture() as other:
        key = run.ref("app/config.toml")
        for invalid in (other.ref("app/config.toml"), "app/config.toml", "../x.txt", ""):
            with pytest.raises(BrokerError, match="invalid_reference"):
                await run.read(invalid, True)
        session = run.session
        run.session = other.session
        with pytest.raises(BrokerError, match="invalid_reference"):
            await run.read(key, True)
        run.session = session
        run.settings.project_read_enabled = False
        with pytest.raises(BrokerError):
            await run.read(key, True)
        run.settings.project_read_enabled = True
        run.deadline = 0
        with pytest.raises(BrokerError):
            await run.read(key, True)


async def test_changed_bytes_and_forged_evidence() -> None:
    with probe.fixture() as run:
        path = "app/config.toml"
        key = run.ref(path)
        evidence = await run.read(key, True)
        for field, value in (
            ("sha256", "0" * 64),
            ("text", "wrong"),
            ("truncated", True),
            ("scope_id", "f" * 64),
            ("path", "old/config.toml"),
            ("start_line", 3),
        ):
            with pytest.raises(BrokerError, match="evidence_mismatch"):
                run.verify(path, dict(evidence, **{field: value}))
        (run.root / path).write_bytes(b"port = 9999")
        with pytest.raises(BrokerError, match="evidence_mismatch"):
            await run.read(key, True)


async def test_cancel_in_flight(monkeypatch: pytest.MonkeyPatch) -> None:
    started = asyncio.Event()

    async def waiting(*args: Any) -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(projects, "invoke", waiting)
    with probe.fixture() as run:
        pending = asyncio.create_task(run.read(run.ref("app/config.toml"), True))
        await asyncio.wait_for(started.wait(), timeout=2)
        await run.engine.gateway.revoke(run.task)
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert not run.engine.gateway.grants and not run.engine.gateway.pending


async def test_scope_version_and_malformed_reference() -> None:
    with probe.fixture() as run, probe.fixture() as other:
        key = run.ref("app/config.toml")
        run.settings.workspace_root = other.root
        with pytest.raises(BrokerError, match="project_scope_changed"):
            await run.read(key, True)
        run.settings.workspace_root = run.root
        run.refresh()
        with pytest.raises(BrokerError, match="invalid_reference"):
            await run.read(key, True)
        with pytest.raises(BrokerError, match="invalid_reference"):
            await run.read([key], True)
        assert not run.engine.gateway.grants


async def test_lookalike_evidence_fields_do_not_compare_as_numbers() -> None:
    with probe.fixture() as run:
        path = "app/config.toml"
        evidence = await run.read(run.ref(path), True)
        with pytest.raises(BrokerError, match="evidence_mismatch"):
            run.verify(path, dict(evidence, start_line=True))


@pytest.mark.parametrize("bound", (False, True))
async def test_unapproved_existing_file_never_dispatched(bound: bool) -> None:
    with probe.fixture() as run:
        (run.root / "outside.txt").write_bytes(b"distractor")
        before = run.engine.store.events(run.task)
        with pytest.raises(BrokerError, match="invalid_reference" if bound else "tool_denied"):
            await run.read("outside.txt", bound)
        assert run.engine.store.events(run.task) == before
        assert not run.engine.gateway.grants


async def test_refresh_while_reading_and_immutable_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with probe.fixture() as run:
        real = projects.invoke

        async def changed(*args: Any) -> dict[str, Any]:
            result = await real(*args)
            run.refresh()
            return result

        monkeypatch.setattr(projects, "invoke", changed)
        with pytest.raises(BrokerError, match="invalid_reference"):
            await run.read(run.ref("app/config.toml"), True)
        with pytest.raises(TypeError):
            run.files["app/config.toml"] = "tamper"  # type: ignore[index]


async def test_manifest_change_blocks_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    with probe.fixture() as run:
        monkeypatch.setattr(run.engine.workflows, "validate", lambda *args: {})
        with pytest.raises(BrokerError, match="capability_changed"):
            await run.read(run.ref("app/config.toml"), True)


def test_claim_requires_the_right_pair_of_sources() -> None:
    assert probe.endpoint_ok("localhost:8081", ["app/config.toml", "docs/service.txt"])
    assert not probe.endpoint_ok("localhost:8080", ["app/config.toml", "docs/service.txt"])
    assert not probe.endpoint_ok("localhost:8081", ["old/config.toml", "docs/service.txt"])


@pytest.mark.parametrize("workflow", [True, False])
@pytest.mark.parametrize("during", [True, False])
async def test_revoked_state_blocks_read(
    monkeypatch: pytest.MonkeyPatch, workflow: bool, during: bool
) -> None:
    with probe.fixture() as run:
        workflows = run.engine.workflows
        cancel = workflows.status if workflow else workflows.store.state
        original = run.engine.gateway.invoke

        async def invoke(*args: Any, **kwargs: Any) -> dict[str, Any]:
            assert during
            result = await original(*args, **kwargs)
            cancel(run.task, "cancelled")
            return result

        if not during:
            cancel(run.task, "cancelled")
        monkeypatch.setattr(run.engine.gateway, "invoke", invoke)
        with pytest.raises(BrokerError, match="grant_expired"):
            await run.read(run.ref("app/config.toml"), True)
