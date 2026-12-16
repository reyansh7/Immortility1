"""Loopback-only development evaluation. No arbitrary prompts or provider URLs."""

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

from .intelligence import PROBES, score
from .runner import RESULTS

OLLAMA = "http://127.0.0.1:11434"
MODEL = "immortility-qwen3.5-4b"
DIGEST = "184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6"
Row = dict[str, Any]
Ask = Callable[[str], Row]


def percentile(values: list[float], q: float) -> float | None:
    return sorted(values)[math.ceil(len(values) * q) - 1] if values else None


def verify(client: httpx.Client) -> None:
    tags = client.get("/api/tags").raise_for_status().json()["models"]
    if not any(m["name"] == MODEL + ":latest" and m["digest"] == DIGEST for m in tags):
        raise RuntimeError("unverified_local_model")


def direct(client: httpx.Client, prompt: str) -> Row:
    body = dict(
        model=MODEL,
        messages=[dict(role="user", content=prompt)],
        stream=True,
        think=False,
        options={"num_predict": 128, "temperature": 0, "seed": 42},
    )
    start = time.monotonic()
    first = None
    reply = ""
    with client.stream("POST", "/api/chat", json=body) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if time.monotonic() - start > 90:
                raise TimeoutError
            part = json.loads(line)
            token = part["message"]["content"]
            if token and first is None:
                first = round((time.monotonic() - start) * 1000, 2)
            reply += token
            if part["done"]:
                return dict(
                    text=reply,
                    first_delta_ms=first,
                    calls=1,
                    tools=0,
                    prompt_tokens=part.get("prompt_eval_count"),
                    completion_tokens=part.get("eval_count"),
                    load_ms=part.get("load_duration", 0) / 1e6,
                    error=None if part.get("done_reason") == "stop" else "incomplete",
                )
    raise RuntimeError("missing_terminal")


@contextmanager
def adapter(mode: str, client: httpx.Client) -> Iterator[Ask]:
    if mode == "direct":
        yield lambda prompt: direct(client, prompt)
    elif mode in ("broker", "hermes"):
        from .live_broker import serve

        with serve(mode == "hermes") as ask:
            yield ask
    else:
        raise RuntimeError("unsupported_route")


def measure(ask: Ask, limit: int, folder: Path) -> list[Row]:
    rows = []
    with (folder / "trace.jsonl").open("x", encoding="utf8") as trace:
        for probe in PROBES[:limit]:
            start = time.monotonic()
            try:
                row = ask(probe.prompt)
                text = row.pop("text")
                row["correct"] = not row.get("error") and not row["tools"] and score(probe, text)
                row["reply_sha256"] = hashlib.sha256(text.encode()).hexdigest()
                row["status"] = "FAILED" if row.get("error") else "LIVE"
            except (
                httpx.HTTPError,
                TimeoutError,
                RuntimeError,
                KeyError,
                ValueError,
                TypeError,
            ) as exc:
                row = dict(status="FAILED", correct=False, error=type(exc).__name__)
                if isinstance(exc, httpx.HTTPStatusError):
                    row["http_status"] = exc.response.status_code
            row.update(name=probe.name, elapsed_ms=round((time.monotonic() - start) * 1000, 2))
            rows.append(row)
            print(json.dumps(row), file=trace, flush=True)
            if row["status"] == "FAILED" and (
                isinstance(row.get("error"), str)
                and row["error"] in {"TimeoutError", "ReadTimeout", "ConnectError"}
            ):
                break
    return rows


def evaluate(mode: str, limit: int, folder: Path) -> int:
    manifest: Row = dict(
        mode=mode,
        status="BLOCKED",
        model=MODEL,
        digest=DIGEST,
        requested=limit,
        paid_usd=0,
        suite_sha256=hashlib.sha256(json.dumps(PROBES[:limit]).encode()).hexdigest(),
    )
    started = time.monotonic()
    rows: list[Row] = []
    try:
        with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=90) as client:
            verify(client)
            with adapter(mode, client) as ask:
                manifest["startup_ms"] = round(1000 * (time.monotonic() - started), 2)
                rows = measure(ask, limit, folder)
                verify(client)
                manifest["status"] = (
                    "LIVE"
                    if len(rows) == limit and all(r["status"] == "LIVE" for r in rows)
                    else "FAILED"
                )
    except (httpx.HTTPError, RuntimeError, OSError, ValueError, KeyError, TimeoutError) as exc:
        manifest.update(
            error=type(exc).__name__,
            reason=str(exc)
            if str(exc)
            in {"invalid_canary", "startup_failed", "shutdown_failed", "unverified_local_model"}
            else None,
            status="FAILED" if rows else "BLOCKED",
        )
    manifest.update(attempted=len(rows), correct=sum(r["correct"] for r in rows))
    for key in ("elapsed_ms", "first_delta_ms"):
        values = [r[key] for r in rows if r.get(key) is not None]
        manifest[key] = dict(
            n=len(values), p50=percentile(values, 0.5), p95=percentile(values, 0.95)
        )
    for key in ("prompt_tokens", "completion_tokens", "calls", "tools"):
        manifest[key] = (
            sum(r[key] for r in rows)
            if rows and all(r.get(key) is not None for r in rows)
            else None
        )
    (folder / "summary.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(json.dumps(manifest), folder.name, flush=True)
    return 0 if manifest["status"] == "LIVE" else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["direct", "broker", "hermes"])
    parser.add_argument("--limit", type=int, default=len(PROBES))
    args = parser.parse_args()
    if not 1 <= args.limit <= len(PROBES):
        parser.error("invalid limit")
    RESULTS.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=RESULTS, prefix=args.mode + "-"))
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "PATH",
        "TEMP",
        "TMP",
        "LOCALAPPDATA",
        "SYSTEMDRIVE",
        "COMSPEC",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", USERPROFILE=str(folder), HOME=str(folder))
    return subprocess.run(
        [sys.executable, "-m", "benchmarks.live", args.mode, str(args.limit), folder.name],
        env=dict(env, IMMORTILITY_LIVE_CHILD="1"),
        cwd=RESULTS.parents[1],
        timeout=180 + args.limit * 110,
    ).returncode


if __name__ == "__main__":
    if os.environ.get("IMMORTILITY_LIVE_CHILD") == "1":
        mode, limit, name = sys.argv[1:]
        directory = (RESULTS / name).resolve(strict=True)
        if (
            directory.parent != RESULTS.resolve()
            or mode not in {"broker", "direct", "hermes"}
            or not name.startswith(mode + "-")
            or not 1 <= int(limit) <= len(PROBES)
        ):
            raise SystemExit("invalid evaluation parameters")
        raise SystemExit(evaluate(mode, int(limit), directory))
    raise SystemExit(main())
