"""Isolated local style ablation and 8192-token capacity check on synthetic prompts."""

import json
import time
from typing import Any

import httpx

from .experiment import PANEL, sha
from .intelligence import PROBES, Probe, score
from .live import MODEL, OLLAMA, Row, verify
from .runner import RESULTS


def variants(system: str) -> dict[str, str]:
    suffix = "Answer in one or two short sentences."
    if not system.endswith(suffix):
        raise ValueError("system style changed")
    return {
        "user_only": "",
        "chat": system,
        "conditional": system.removesuffix(suffix)
        + "Follow the requested output format exactly. Otherwise answer in one or two short sentences.",
    }


def request(probe: Probe, system: str) -> Row:
    messages = []
    if system:
        messages.append(dict(role="system", content=system))
    messages.append(dict(role="user", content=probe.prompt))
    return dict(
        model=MODEL,
        stream=False,
        think=False,
        messages=messages,
        options=dict(num_ctx=8192, num_predict=128, temperature=0, seed=42),
    )


def measure(client: httpx.Client, body: Row, probe: Probe) -> Row:
    started = time.monotonic()
    row: dict[str, Any] = dict(exact=False, request_sha256=sha(body))
    try:
        response = client.post("/api/chat", json=body)
        if response.is_error:
            row["error"] = response.status_code
        else:
            result = response.json()
            reply = result["message"]["content"]
            row.update(
                exact=result["done_reason"] == "stop" and score(probe, reply),
                stop=result["done_reason"],
                prompt_tokens=result["prompt_eval_count"],
                answer_tokens=result["eval_count"],
                reply_sha256=sha(reply),
            )
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        row["error"] = type(exc).__name__
    row["wall_ms"] = round((time.monotonic() - started) * 1000, 2)
    return row


def main() -> None:
    from .worker import ROOT
    from immortility_broker.dialogue import chat_system

    systems = variants(chat_system("local", MODEL))
    names = list(systems)
    cases = list(PANEL) + list(PROBES[26:30])
    path = RESULTS / f"p3-style-{time.time_ns()}.jsonl"
    if ROOT != RESULTS.parents[1]:
        raise ValueError("unexpected root")
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=90) as client:
        verify(client)
        if client.get("/api/ps").raise_for_status().json()["models"]:
            raise ValueError("requires idle local runtime")
        warmup = Probe("warmup", "Say hello.", "hello")
        client.post("/api/chat", json=request(warmup, "")).raise_for_status()
        try:
            with path.open("x", encoding="utf8") as out:
                for rep in range(3):
                    for i, probe in enumerate(cases):
                        offset = (rep + i) % 3
                        for arm in names[offset:] + names[:offset]:
                            row = measure(client, request(probe, systems[arm]), probe)
                            models = client.get("/api/ps").raise_for_status().json()["models"]
                            if (
                                len(models) != 1
                                or models[0]["name"] != MODEL + ":latest"
                                or models[0]["context_length"] != 8192
                                or not models[0]["size_vram"]
                            ):
                                raise ValueError("placement changed")
                            print(
                                json.dumps(dict(row, arm=arm, probe=probe.name, repeat=rep)),
                                file=out,
                                flush=True,
                            )
            verify(client)
        finally:
            client.post(
                "/api/chat", json=dict(model=MODEL, messages=[], keep_alive=0)
            ).raise_for_status()
    print(path.name)


if __name__ == "__main__":
    main()
