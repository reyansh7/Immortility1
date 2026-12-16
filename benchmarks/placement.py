"""Observe loaded model placement and cold/warm costs. No model management beyond unloading this benchmark model."""

import argparse
import hashlib
import json
import time
from typing import Any

import httpx

from .runner import RESULTS
from .live import MODEL, OLLAMA, verify


def run(client: httpx.Client, context: int, index: int) -> dict[str, Any]:
    # Vary the first token to limit cross-trial prompt prefix reuse.
    prompt = f"{index}. " + "blue green " * (context // 8) + "List integers from 1 to 80 in order."
    body = dict(
        model=MODEL,
        stream=True,
        think=False,
        messages=[dict(role="user", content=prompt)],
        options=dict(num_ctx=context, num_predict=64, temperature=0, seed=42),
    )
    start = time.monotonic()
    first = None
    with client.stream("POST", "/api/chat", json=body) as res:
        res.raise_for_status()
        for line in res.iter_lines():
            data = json.loads(line)
            if data["message"]["content"] and first is None:
                first = round((time.monotonic() - start) * 1000, 2)
            if data["done"]:
                break
        else:
            raise RuntimeError("incomplete stream")
    elapsed = round((time.monotonic() - start) * 1000, 2)
    loaded = client.get("/api/ps").raise_for_status().json()["models"]
    if len(loaded) != 1 or loaded[0]["name"] != MODEL + ":latest":
        raise RuntimeError("unexpected concurrent placement")
    row = loaded[0]
    return dict(
        index=index,
        context=row["context_length"],
        vram=row["size_vram"],
        size=row["size"],
        tokens=data["prompt_eval_count"],
        generated=data["eval_count"],
        load_ms=round(data["load_duration"] / 1e6, 2),
        prefill_ms=round(data["prompt_eval_duration"] / 1e6, 2),
        decode_tps=round(data["eval_count"] * 1e9 / data["eval_duration"], 2),
        first_ms=first,
        elapsed_ms=elapsed,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("placement", choices=["cpu", "gpu"])
    args = parser.parse_args()
    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=360) as client:
        verify(client)
        if client.get("/api/ps").raise_for_status().json()["models"]:
            raise RuntimeError("an idle model server is required")
        info = client.post("/api/show", json={"model": MODEL}).raise_for_status().json()
        print(
            info["details"]["quantization_level"],
            hashlib.sha256(info["template"].encode()).hexdigest(),
        )
        with (RESULTS / f"p3-{args.placement}-{time.time_ns()}.jsonl").open("x") as out:
            for context in (4096, 8192):
                for i in range(4):
                    row = run(client, context, i)
                    print(json.dumps(row), file=out, flush=True)
                    print(row, flush=True)
                    if bool(row["vram"]) != (args.placement == "gpu") or row["context"] != context:
                        raise RuntimeError("placement/context mismatch")
                client.post(
                    "/api/chat", json={"model": MODEL, "messages": [], "keep_alive": 0}
                ).raise_for_status()
        verify(client)


if __name__ == "__main__":
    main()
