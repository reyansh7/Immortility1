"""Engineering check: does the pinned local model map plain questions onto observed fields?

Development questions written alongside the code, not an evaluation panel. Run with the pinned
private Ollama on 127.0.0.1:11439. Every model call is appended to the Phase 7 ledger.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

from immortility_broker.config import Settings
from immortility_broker.contracts import BrokerError
from immortility_broker.file_answers import ask_local
from immortility_broker.providers import ModelOffer
from immortility_broker.question import answer, inventory, messages, parse_plan

MODEL = "immortility-qwen3.5-4b"
DIGEST = "184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6"
URL = "http://127.0.0.1:11439"
LEDGER = Path(__file__).parent / "results" / "p7-ledger.jsonl"
MAX_CALLS, ENGINEERING_CALLS = 512, 80

FILES = {
    "greenhouse.json": json.dumps(
        {
            "north": {"target_temp": 21, "vents": 6, "crop": "basil"},
            "south": {"target_temp": 24, "vents": 4, "crop": "chili"},
            "irrigation": {"litres_per_day": 380, "enabled": True},
        }
    ),
    "staff.txt": "lead=Marisol\non_call=Devraj\nheadcount=9\nshift_hours=10\n",
    "costs.txt": "seed_order=420\nwater_bill=185\nbudget_limit=600\n",
}

# question, follow-up context, expected outcome, expected last line (None: not checked)
CASES: list[tuple[str, list[dict], str, str | None]] = [
    ("Who is the lead?", [], "complete", 'staff.txt#/lead = "Marisol"'),
    ("Who should I call tonight?", [], "inferred", 'staff.txt#/on_call = "Devraj"'),
    ("What is the target temp in the south house?", [], "complete", "south/target_temp = 24"),
    ("How warm do we keep the north side?", [], "inferred", "north/target_temp = 21"),
    ("What is the target temp?", [], "ambiguous", None),
    ("Add the seed order and the water bill.", [], "complete", "sum = 605"),
    (
        "How much hotter is the south target temp than the north one?",
        [],
        "complete",
        "difference = 3",
    ),
    (
        "If the water bill is greater than 200, who is the lead, otherwise who is on call?",
        [],
        "complete",
        'staff.txt#/on_call = "Devraj"',
    ),
    ("What is the wifi password?", [], "not_found", None),
    ("Write a poem about the greenhouse.", [], "unsupported", None),
    (
        "And how many vents does it have?",
        [
            {
                "question": "What is the target temp in the south house?",
                "fields": ["greenhouse.json#/south/target_temp"],
            }
        ],
        "complete",
        "south/vents = 4",
    ),
    ("Is irrigation enabled, and how many litres per day does it use?", [], "complete", None),
]


class _Port(httpx.AsyncBaseTransport):
    """The broker's local route names port 11434; this run uses the private runtime."""

    def __init__(self) -> None:
        self.inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        request.url = request.url.copy_with(port=11439)
        return await self.inner.handle_async_request(request)


def used_calls() -> int:
    if not LEDGER.exists():
        return 0
    return sum(1 for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip())


def record(row: dict) -> None:
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


async def main() -> int:
    async with httpx.AsyncClient(trust_env=False, timeout=60) as probe:
        tags = (await probe.get(f"{URL}/api/tags")).json()["models"]
    found = [m for m in tags if m["name"] in (MODEL, f"{MODEL}:latest")]
    if not found or found[0]["digest"] != DIGEST:
        print("BLOCKED: the pinned model digest is not what this runtime serves")
        return 2
    settings = Settings(_env_file=None, local_model_key="ollama-loopback")
    offer = ModelOffer(
        route_id=f"local/{MODEL}", provider="local", model_id=MODEL, context_tokens=4096
    )
    passed = 0
    fields, skipped = inventory(FILES)
    async with httpx.AsyncClient(transport=_Port(), trust_env=False, timeout=90) as client:
        for number, (question, previous, outcome, last) in enumerate(CASES, 1):
            if used_calls() >= min(MAX_CALLS, ENGINEERING_CALLS):
                print("BLOCKED: the engineering call limit is reached")
                return 2
            started = time.perf_counter()
            raw, usage, result = "", {}, {"outcome": "error", "text": ""}
            try:
                raw, usage = await ask_local(
                    client, settings, offer, messages(question, fields, previous)
                )
                result = answer(question, parse_plan(raw), fields, skipped, previous=previous)
            except BrokerError as error:
                result = {"outcome": "error", "text": error.code}
            seconds = round(time.perf_counter() - started, 2)
            ok = result["outcome"] == outcome and (
                last is None or (result["text"].splitlines() or [""])[-1].endswith(last)
            )
            passed += ok
            record(
                dict(
                    stage="engineering",
                    case=number,
                    at=time.time(),
                    seconds=seconds,
                    prompt_tokens=usage.get("prompt_tokens"),
                    completion_tokens=usage.get("completion_tokens"),
                    outcome=result["outcome"],
                    expected=outcome,
                    ok=ok,
                    raw=raw,
                )
            )
            print(
                f"{number:2} {'ok  ' if ok else 'MISS'} {seconds:5.2f}s "
                f"{usage.get('prompt_tokens')}tok {result['outcome']:11} {question}"
            )
            if not ok:
                print(f"     plan: {raw}")
                print(f"     got: {result['text']!r}")
    print(f"{passed}/{len(CASES)}; ledger total {used_calls()}")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
