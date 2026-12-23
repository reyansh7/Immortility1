"""A slow cancellation must not release the slot of the task admitted after it."""

import asyncio

from immortility_broker.app import create_app
from immortility_broker.config import Settings
from immortility_broker.contracts import TaskRequest


async def test_cancel_leaves_the_next_tasks_slot_alone(tmp_path):
    app = create_app(Settings(_env_file=None, data_dir=tmp_path), "x" * 40)
    engine, store = app.state.engine, app.state.store
    session = store.session()["id"]

    def admit(name):
        task, _ = store.create(
            TaskRequest(session_id=session, request_id=name, content="x", cloud_consent=True)
        )
        store.state(task["task_id"], "queued")
        store.state(task["task_id"], "running")
        return task["task_id"]

    first = admit("first")
    released, finish = asyncio.Event(), asyncio.Event()

    async def slow_to_finish():
        try:
            await asyncio.Event().wait()
        finally:
            # Like a file question: the slot is free while its gateway is still torn down.
            engine.active = None
            released.set()
            await finish.wait()

    engine.active, engine.worker = first, asyncio.create_task(slow_to_finish())
    await asyncio.sleep(0)
    try:
        cancelling = asyncio.create_task(engine.cancel(first))
        await asyncio.wait_for(released.wait(), 2)
        second = admit("second")
        engine.active, engine.inference_allowed = second, True
        finish.set()
        await asyncio.wait_for(cancelling, 2)
        assert engine.active == second
        assert engine.inference_allowed is True
        assert store.get(first)["status"] == "cancelled"
        assert store.get(second)["status"] == "running"
    finally:
        store.db.close()
