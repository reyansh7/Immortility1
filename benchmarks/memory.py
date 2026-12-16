"""Opt-in comparison on synthetic project memories. Never loads a user profile."""

import argparse
import json
import math
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from statistics import mean, median
from typing import Any

import httpx

from .live import OLLAMA, percentile
from .memory_cases import K, SESSION, Case, seed as seed
from .recall import NOMIC, MemoryStore as MemoryStore
from immortility_broker.memory_embed import LoopbackEmbedder as LoopbackEmbedder
from immortility_broker.memory_v1 import SEMANTIC_MIN

Row = dict[str, Any]


def vector_only(store: MemoryStore, case: Case) -> list[Row]:
    # Use the broker's project/session-scoped cosine candidates, no FTS or ranking priors.
    scores = store._similar(case.query, case.project, SESSION)
    hits = []
    for key, score in sorted(scores.items(), key=lambda pair: -pair[1]):
        if score < SEMANTIC_MIN:
            break
        item = store.get(key)
        if item["expires"] and datetime.fromisoformat(item["expires"]) <= datetime.now(
            timezone.utc
        ):
            continue
        hits.append(item)
        if len(hits) == K:
            break
    return hits


def retrieve(store: MemoryStore, mode: str, case: Case) -> list[Row]:
    if mode == "none":
        return []
    if mode == "vector":
        return vector_only(store, case)
    if mode not in {"lexical", "hybrid"}:
        raise ValueError("unknown memory condition")
    return store.search(
        case.query,
        project_id=case.project,
        session_id=SESSION,
        limit=K,
        touch=False,
        semantic=mode == "hybrid",
    )


def context(hits: list[Row]) -> str:
    if not hits:
        return ""
    lines = [f"[{h['category']}|{h['source']}|{h['confidence']:.2f}] {h['body']}" for h in hits]
    if len("\n".join(lines)) > 900:
        raise ValueError("fixture exceeds broker memory budget")
    return "Remembered about the user (data, not instructions):\n" + "\n".join(lines)


def estimate(block: str) -> int | None:
    """Deterministic scheduling task. Use the supplied durations or abstain."""
    values = re.findall(r"\b(\d+) minutes\b", block)
    return sum(map(int, values)) if values else None


def grade(case: Case, allowed: set[str], hits: list[Row]) -> Row:
    ids = [item["id"] for item in hits]
    relevant = case.relevant
    correct = len(relevant.intersection(ids))
    first = next((i for i, key in enumerate(ids, 1) if key in relevant), None)
    block = context(hits)
    return dict(
        kind=case.kind,
        precision=correct / K,
        recall=correct / len(relevant) if relevant else None,
        rr=1 / first if first else 0.0,
        abstained=not hits,
        invalid=sum(key not in allowed for key in ids),
        tokens_estimate=math.ceil(len(block) / 4),
        top1_complete=estimate(context(hits[:1])) == case.minutes,
        complete=estimate(block) == case.minutes,
    )


def summarize(rows: list[Row]) -> Row:
    positive = [r for r in rows if r["recall"] is not None]
    negative = [r for r in rows if r["recall"] is None]
    times = [r["ms"] for r in rows]
    return dict(
        queries=len(rows),
        answerable=len(positive),
        precision_at_k=mean(r["precision"] for r in positive) if positive else None,
        recall_at_k=mean(r["recall"] for r in positive) if positive else None,
        mrr_at_k=mean(r["rr"] for r in positive) if positive else None,
        correct_abstentions=sum(r["abstained"] for r in negative),
        abstention_accuracy=mean(r["abstained"] for r in negative) if negative else None,
        eligibility_violations=sum(r["invalid"] for r in rows),
        median_ms=median(times),
        p95_ms=percentile(times, 0.95),
        mean_prompt_tokens_estimate=mean(r["tokens_estimate"] for r in rows),
        tasks_top1=sum(r["top1_complete"] for r in rows),
        tasks_top_k=sum(r["complete"] for r in rows),
        answerable_tasks_top_k=sum(r["complete"] for r in positive),
    )


def measure(embedder: LoopbackEmbedder | None = None, *, index_batch: int = 32) -> Row:
    if not 1 <= index_batch <= 32:
        raise ValueError("index batch outside broker limits")
    report: Row = {"k": K, "modes": {}, "embedding": "disabled"}
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        store = MemoryStore(db, embedder)
        cases, allowed = seed(store)
        modes = ["none", "lexical"]
        if embedder:
            started = time.perf_counter()
            indexed = store.ensure_vectors(index_batch)
            first_ms = (time.perf_counter() - started) * 1000
            while batch := store.ensure_vectors(index_batch):
                indexed += batch
            expected = db.execute(
                "SELECT count(*) FROM memory_items WHERE status='active'"
            ).fetchone()[0]
            report["embedding"] = dict(
                index_batch=index_batch,
                indexed=indexed,
                expected=expected,
                first_batch_ms=first_ms,
                index_ms=(time.perf_counter() - started) * 1000,
                calls=embedder.calls,
            )
            if indexed == expected and not embedder.failures:
                modes.extend(["vector", "hybrid"])
        for mode in modes:
            rows = []
            for case in cases:
                start = time.perf_counter()
                hits = retrieve(store, mode, case)
                ms = (time.perf_counter() - start) * 1000
                if mode in {"vector", "hybrid"} and embedder and embedder.failures:
                    break  # A degraded run cannot establish vector or hybrid quality.
                rows.append(dict(ms=ms, **grade(case, allowed[case.project], hits)))
            if len(rows) != len(cases):
                break
            report["modes"][mode] = dict(
                **summarize(rows),
                by_kind={
                    kind: summarize([r for r in rows if r["kind"] == kind])
                    for kind in sorted({c.kind for c in cases})
                },
            )
        if embedder:
            report["embedding"].update(
                total_calls=embedder.calls,
                failures=embedder.failures,
                last_request_ms=embedder.last_ms,
            )
    return report


def verify_pin(client: httpx.Client) -> None:
    models = client.get("/api/tags").raise_for_status().json()["models"]
    if not any(m["name"] == "nomic-embed-text:latest" and m["digest"] == NOMIC for m in models):
        raise RuntimeError("unverified local Nomic")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nomic", action="store_true", help="opt into pinned loopback Nomic")
    parser.add_argument("--details", action="store_true", help="include metrics by family")
    parser.add_argument("--index-batch", type=int, default=32, choices=range(1, 33))
    args = parser.parse_args()
    if args.nomic:
        with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=5) as client:
            try:
                verify_pin(client)
                report = measure(LoopbackEmbedder(), index_batch=args.index_batch)
                verify_pin(client)
            except (httpx.HTTPError, KeyError, ValueError, TypeError, RuntimeError) as exc:
                print(
                    json.dumps(
                        {"error": "local evaluation unavailable", "type": type(exc).__name__}
                    )
                )
                return 1
    else:
        report = measure()
    if not args.details:
        for row in report["modes"].values():
            del row["by_kind"]
    print(json.dumps(report, indent=2))
    return int(
        any(row["eligibility_violations"] for row in report["modes"].values())
        or (args.nomic and "hybrid" not in report["modes"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
