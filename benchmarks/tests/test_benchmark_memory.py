"""Development memory comparison uses no model or real network."""

import sqlite3
from contextlib import closing
from typing import Any

import httpx
import pytest

from benchmarks.memory import MemoryStore, LoopbackEmbedder, grade, measure, seed, verify_pin
from benchmarks.memory_faults import probe


def test_cases_and_scoring() -> None:
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        store = MemoryStore(db)
        cases, allowed = seed(store)
        assert len({c.query for c in cases}) == len(cases) == 120
        assert len({c.kind for c in cases}) == 12
        case = next(c for c in cases if c.kind == "multiple")
        relevant = [store.get(i) for i in case.relevant]
        good = grade(case, allowed[case.project], relevant)
        assert good["recall"] == good["rr"] == 1
        assert good["precision"] == 2 / 3 and good["complete"] and not good["top1_complete"]
        alien = next(c for c in cases if c.project != case.project and c.relevant)
        wrong = store.get(next(iter(alien.relevant)))
        bad = grade(case, allowed[case.project], [wrong, relevant[0]])
        assert bad["invalid"] == 1 and bad["recall"] == bad["rr"] == 0.5
        assert not bad["complete"]


def test_offline_modes() -> None:
    modes = measure()["modes"]
    assert set(modes) == {"none", "lexical"}
    assert modes["none"]["correct_abstentions"] == modes["none"]["tasks_top_k"] == 50
    lexical = modes["lexical"]
    assert lexical["eligibility_violations"] == 0
    assert lexical["by_kind"]["multiple"]["recall_at_k"] == 1
    assert lexical["by_kind"]["paraphrase"]["recall_at_k"] == 0
    assert lexical["mean_prompt_tokens_estimate"] > 0
    assert lexical["tasks_top1"] > lexical["tasks_top_k"]


def test_mock_vector_comparison() -> None:
    def post(url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        return {"embeddings": [[1.0] * 8 for _ in body["input"]]}

    report = measure(LoopbackEmbedder(post=post))
    assert set(report["modes"]) == {"none", "lexical", "vector", "hybrid"}
    assert report["embedding"]["indexed"] > 32
    assert report["embedding"]["total_calls"] == report["embedding"]["calls"] + 240
    assert all(m["eligibility_violations"] == 0 for m in report["modes"].values())


def test_no_degraded_vector_results() -> None:
    report = measure(LoopbackEmbedder(post=lambda *_: {}))
    assert report["embedding"]["failures"] == 1
    assert set(report["modes"]) == {"none", "lexical"}


def test_bad_pin() -> None:
    fake = httpx.MockTransport(
        lambda _: httpx.Response(
            200, json={"models": [{"name": "nomic-embed-text:latest", "digest": "wrong"}]}
        )
    )
    with httpx.Client(transport=fake, base_url="http://127.0.0.1") as client:
        with pytest.raises(RuntimeError):
            verify_pin(client)


def test_breaker_recovery() -> None:
    result = probe()
    assert result["overlap_succeeded"] and result["failures"] == 1
    assert result["breaker_skipped_http"] and result["recovered"]


def test_index_batch_respects_broker_limits() -> None:
    for batch in (0, 33):
        with pytest.raises(ValueError):
            measure(index_batch=batch)
