"""Offline fault injection for the shared loopback embedder. No actual HTTP."""

import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from typing import Any

from .recall import MemoryStore
from immortility_broker.memory_embed import LoopbackEmbedder
from immortility_broker.memory_embed import BREAKER_SECONDS


def probe() -> dict[str, Any]:
    gate = Barrier(2, timeout=5)
    now = 0.0

    def post(url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        if not now:
            gate.wait()
            if "slow" in body["input"][0]:
                time.sleep(0.01)
                raise TimeoutError("synthetic contention")
        return {"embeddings": [[1.0] * 8 for _ in body["input"]]}

    adapter = LoopbackEmbedder(post=post, clock=lambda: now)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        store = MemoryStore(db, adapter)
        target = store.write("slow bicycle repairs", category="semantic", source="user")

        def lookup() -> float:
            start = time.perf_counter()
            hits = store.search("bicycle", touch=False)
            elapsed = (time.perf_counter() - start) * 1000
            if [h["id"] for h in hits] != [target["id"]]:
                raise RuntimeError("missing lexical fallback")
            return elapsed

        with ThreadPoolExecutor(max_workers=1) as pool:
            other = pool.submit(adapter.embed, ["independent"], query=True)
            failed_ms = lookup()
            peer_succeeded = other.result() is not None
        calls = adapter.calls
        open_ms = lookup()
        skipped = adapter.calls == calls and not adapter.available()
        now += BREAKER_SECONDS + 1
        recovered_ms = lookup()
        return dict(
            transport="mocked",
            overlap_succeeded=peer_succeeded,
            failures=adapter.failures,
            failed_index_then_lexical_ms=failed_ms,
            breaker_seconds=BREAKER_SECONDS,
            breaker_skipped_http=skipped,
            breaker_lexical_ms=open_ms,
            recovered_ms=recovered_ms,
            recovered=adapter.available() and adapter.calls == calls + 2,
        )


if __name__ == "__main__":
    result = probe()
    print(json.dumps(result))
    raise SystemExit(
        int(
            not (
                result["overlap_succeeded"]
                and result["failures"] == 1
                and result["breaker_skipped_http"]
                and result["recovered"]
            )
        )
    )
