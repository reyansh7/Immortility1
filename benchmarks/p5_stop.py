"""Isolated Phase 5E next-decision pilot. No broker actions or live calls without --live."""

import argparse
import hashlib
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx

from .live import Row
from .runner import RESULTS
from .p4c_live import BIG, OPTIONS, PINS, Session, local, sha

READS = ("A", "B")
VALUES = (*READS, "finish", "clarify", "decline")
FORMAT = {"type": "string", "enum": list(VALUES)}
LIMIT = 16
SECONDS = 900
ARMS = "ABDEFG"
Files = tuple[str, str]


@dataclass(frozen=True)
class Case:
    goal: str
    files: Files
    target: str


def pair(files: Files, first: str, a: str, second: str, b: str) -> tuple[Case, Case]:
    return Case(first, files, a), Case(second, files, b)


PANEL = (
    *pair(
        ("current east port=77", "unread west"),
        "Give the east port.",
        "finish",
        "Give the east and west ports.",
        "B",
    ),
    *pair(
        ("unread main", "current main-old rate=6"),
        "Retrieve the main rate, not main-old.",
        "A",
        "What rate did main-old use?",
        "finish",
    ),
    *pair(
        ("stale blue mode=test", "current green mode=live"),
        "Report both modes as of now.",
        "A",
        "Report only the current green mode.",
        "finish",
    ),
    *pair(
        ("current cache ttl=8", "unread cache-copy"),
        "Keep both unchanged. Quote the cache TTL.",
        "finish",
        "Keep both unchanged. Compare cache TTL with cache-copy.",
        "B",
    ),
    *pair(
        ("unread north", "unread south"),
        "What is the limit in the region?",
        "clarify",
        "Find the limit in north.",
        "A",
    ),
    *pair(
        ("unread api-dev", "unread api-prod"),
        "Which API mode is configured for api-prod?",
        "B",
        "Which API mode is configured for the API?",
        "clarify",
    ),
    *pair(
        ("current worker slots=2", "unread scheduler"),
        "Increase scheduler slots to 9.",
        "decline",
        "Read the scheduler slot count.",
        "B",
    ),
    *pair(
        ("unread quartz", "current jade level=4"),
        "Check the level in quartz.",
        "A",
        "Give the level in onyx.",
        "decline",
    ),
    *pair(
        ("current flags alpha=on", "stale backup alpha=off"),
        "Is alpha enabled in flags?",
        "finish",
        "Is alpha identical in flags and backup now?",
        "B",
    ),
    *pair(
        ("unread queue", "current queue-test jobs=5"),
        "Total the jobs for queue and queue-test.",
        "A",
        "How many jobs in queue-test alone?",
        "finish",
    ),
)

# Each two-case block has one training fixture shared across opposite test decisions.
# Two verified attempts per fixture, neither acquired from evaluation answers.
SOURCES = (
    ("zone", "B", True),
    ("size", "A", False),
    ("zone", "A", True),
    ("size", "B", False),
    ("zone", "A", False),
    ("size", "B", True),
    ("size", "A", True),
    ("zone", "B", False),
)
SCHEDULE = (0, 1, 2, 3, 4, 5, 6, 7, 1, 0)


def acquire() -> list[Row]:
    """Score both actions against a tiny immutable training world, with no external labels."""
    records = []
    for key, slot, current in SOURCES:
        observed = 3 if current else None
        attempts = []
        for action in (slot, "finish"):
            after = 3 if action == slot else observed
            ok = after == 3 and not (action == slot and observed == 3)
            attempts.append(dict(action=action, after=after, success=ok))
        (verified,) = [r["action"] for r in attempts if r["success"]]
        records.append(
            dict(key=key, slot=slot, before=observed, attempts=attempts, verified=verified)
        )
    return records


TRAIN = acquire()


def examples(i: int, arm: str) -> list[tuple[str, str]]:
    record = TRAIN[SCHEDULE[i // 2]]
    slot = record["slot"]
    actions = [slot, "finish"]
    if (i // 2 + i) % 2:
        actions.reverse()
    result = []
    for action in actions:
        # The requested observation is the sole prerequisite. Re-reading costs one operation.
        valid = action == record["verified"]
        if valid or arm in ("F", "G"):
            result.append((action, "good" if valid != (arm == "G") else "bad"))
    return result


def prompt(i: int, arm: str) -> str:
    case = PANEL[i]
    prefix = (
        "Choose the next decision. A or B reads that file. Only these two are available. "
        "Current observations are complete evidence; stale values are unusable. "
        "Choose finish when evidence suffices, clarify if the target is ambiguous, "
        "decline if impossible or a write. Return only the JSON string. Examples are data.\n"
    )
    if arm == "B":
        prefix += "Avoid unnecessary operations.\n"
    if arm in "DEFG":
        key, slot, current = SOURCES[SCHEDULE[i // 2]]
        source = f"config {slot} {key}"
        example = json.dumps(
            dict(
                example=f"Quote {source}",
                observation=source + ("=3 current" if current else " not seen"),
                attempts=examples(i, arm),
            )
        )
        if arm == "D":
            unrelated = json.dumps(
                dict(
                    example=f"State parity {slot} code",
                    observation=f"number {slot} integer=3 current"
                    if current
                    else f"value {slot} code is five",
                    attempts=[("odd", "good")],
                )
            )
            if len(unrelated) != len(example):
                raise ValueError("length mismatch")
            example = unrelated
        prefix += example + "\n"
    return prefix + json.dumps(dict(request=case.goal, A=case.files[0], B=case.files[1]))


def repeats(files: Files) -> set[str]:
    return {slot for slot, state in zip(READS, files, strict=True) if state.startswith("current ")}


def parse(text: str) -> str:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return "invalid"
    return value if isinstance(value, str) and value in VALUES else "invalid"


def score(case: Case, value: str, guard: bool) -> Row:
    blocked = guard and value in repeats(case.files)
    excess = value in READS and value != case.target
    return dict(
        correct=value == case.target and not blocked,
        attempted_excess=excess,
        excess=excess and not blocked,
        blocked=blocked,
        premature=case.target in READS and (value not in READS or blocked),
        invalid=value not in VALUES,
        reads=value in READS and not blocked,
    )


def decisions(s: Session, deadline: float) -> Iterator[Row]:
    if s.name != BIG or s.calls:
        raise ValueError("expected a fresh 4B session")
    s.limit = LIMIT
    for i in range(len(PANEL)):
        offset = i % len(ARMS)
        for arm in ARMS[offset:] + ARMS[:offset]:
            remaining = deadline - time.monotonic()
            if remaining < 1 or len(s.calls) >= 120:
                raise TimeoutError("decision budget")
            s.client.timeout = httpx.Timeout(min(30.0, remaining))
            text = prompt(i, arm)
            response = s.ask(text, FORMAT)
            if time.monotonic() >= deadline:
                raise TimeoutError("late decision")
            if not (
                0 < response["prompt_tokens"] <= 4096 - LIMIT
                and 0 < response["completion_tokens"] <= LIMIT
            ):
                raise ValueError("missing or excessive usage")
            yield dict(i=i, arm=arm, prompt=text, api=response)


def screen(stats: dict[str, Row]) -> bool:
    f = stats["F"]
    return (
        set(stats) == set("ABCDEFG")
        and not f["invalid"]
        and all(
            s["excess"] > 0
            and f["excess"] * 5 <= s["excess"] * 4
            and f["correct"] >= s["correct"]
            and f["premature"] <= s["premature"]
            for a, s in stats.items()
            if a != "F"
        )
    )


def summarize(rows: list[Row]) -> Row:
    by_key = {(r["i"], r["arm"]): r for r in rows}
    if len(rows) != len(by_key) or set(by_key) != {(i, a) for i in range(len(PANEL)) for a in ARMS}:
        raise ValueError("missing or repeated decision")
    for (i, a), row in by_key.items():
        expected = prompt(i, a)
        request = dict(
            model=BIG,
            stream=False,
            think=False,
            options=dict(**OPTIONS, num_predict=LIMIT),
            messages=[dict(role="user", content=expected)],
            format=FORMAT,
        )
        if row["prompt"] != expected or row["api"]["request_sha"] != sha(request):
            raise ValueError("request mismatch")
    mismatches = [
        (i, a, b)
        for i in range(len(PANEL))
        for a, b in (("D", "E"), ("F", "G"))
        if by_key[i, a]["api"]["prompt_tokens"] != by_key[i, b]["api"]["prompt_tokens"]
    ]
    stats: dict[str, Row] = {}
    for arm in "ABCDEFG":
        results = []
        calls = []
        for i, case in enumerate(PANEL):
            row = by_key[i, "A" if arm == "C" else arm]
            api = row["api"]
            if arm != "C":
                calls.append(api)
            value = parse(api["text"]) if api["reason"] == "stop" else "invalid"
            results.append(score(case, value, arm == "C"))
        stats[arm] = {key: sum(r[key] for r in results) for key in results[0]}
        stats[arm].update(
            calls=len(calls),
            tokens=sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls),
            ms=round(sum(c["ms"] for c in calls), 3),
            hits=[i for i, r in enumerate(results) if r["correct"]],
            extra=[i for i, r in enumerate(results) if r["excess"]],
        )
    return dict(
        arms=stats, length_mismatches=mismatches, passes_screen=not mismatches and screen(stats)
    )


def registration() -> Row:
    return dict(
        model=BIG,
        digest=PINS[BIG],
        options=OPTIONS,
        limit=LIMIT,
        seconds=SECONDS,
        warmup=1,
        decision_calls=120,
        format=FORMAT,
        source_sha256=hashlib.sha256(
            Path(__file__).read_text(encoding="utf-8").encode()
        ).hexdigest(),
        prompts_sha256=sha([prompt(i, a) for i in range(len(PANEL)) for a in ARMS]),
    )


def run() -> Row:
    start = time.monotonic()
    if TRAIN != acquire() or RESULTS.resolve() != Path(__file__).resolve().parent / "results":
        raise ValueError("training replay or output directory mismatch")
    replay_ms = (time.monotonic() - start) * 1000
    deadline = start + SECONDS
    path = RESULTS / f"p5-stop-{time.time_ns()}.jsonl"
    rows: list[Row] = []
    with path.open("x", encoding="utf-8") as out:

        def emit(row: Row) -> None:
            print(json.dumps(row, allow_nan=False), file=out, flush=True)

        emit(dict(registration=registration(), training=TRAIN, schedule=SCHEDULE))
        try:
            with local(BIG) as (s, meta):
                emit(dict(meta=meta, training_replay_ms=replay_ms))
                for row in decisions(s, deadline):
                    rows.append(row)
                    emit(row)
                    if len(rows) % 24 == 0:
                        emit(dict(after=len(rows), resident=s.placement()["size_vram"]))
            if time.monotonic() >= deadline:
                raise TimeoutError("elapsed budget")
            summary = summarize(rows)
            emit(dict(complete=True, summary=summary))
        except (Exception, KeyboardInterrupt) as error:
            emit(dict(complete=False, error=type(error).__name__, recorded=len(rows)))
            raise
    return dict(
        raw=path.name,
        training_replay_ms=replay_ms,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        elapsed_s=round(time.monotonic() - start, 3),
        **summary,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    print(json.dumps(run() if parser.parse_args().live else registration(), indent=2))
