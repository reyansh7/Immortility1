"""Synthetic, tool-free local comparisons. Run inside an environment-filtered worker."""

import argparse
import hashlib
import json
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx

from .intelligence import PROBES, Probe, score
from .runner import RESULTS
from .live import MODEL, OLLAMA, DIGEST, Ask, Row, direct, verify

ROUTES = ("direct", "broker", "hermes")
PANEL = PROBES[::5]
ENDPOINT = OLLAMA + "/v1/chat/completions"


def sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def canonical(prompt: str) -> Row:
    return dict(
        model=MODEL,
        messages=[dict(role="user", content=prompt)],
        n=1,
        stream=True,
        stream_options={"include_usage": True},
        temperature=0,
        seed=42,
        reasoning_effort="none",
        max_tokens=64,
    )


def metadata(body: Row, prompt: str) -> Row:
    msgs = body["messages"]
    strings = [m.get("content") or "" for m in msgs]

    def size(v: Any) -> int:
        return len(v.encode()) if isinstance(v, str) else len(json.dumps(v).encode())

    return dict(
        request_sha256=sha(body),
        system_bytes=sum(
            size(s) for s, m in zip(strings, msgs, strict=True) if m["role"] == "system"
        ),
        user_bytes=size(prompt),
        schema_bytes=size(body["tools"]) if body.get("tools") else 0,
        other_bytes=sum(
            size(s) for s, m in zip(strings, msgs, strict=True) if m["role"] != "system"
        )
        - sum(size(prompt) for s in strings if prompt in s),
        full_user_present=any(prompt in s for s in strings),
        messages=len(msgs),
        generation={
            k: body.get(k) for k in ("max_tokens", "temperature", "seed", "reasoning_effort")
        },
    )


def parse_line(line: str, meta: Row) -> str:
    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
        return ""
    obj = json.loads(line[5:])
    if obj.get("error"):
        raise ValueError("provider stream error")
    if obj.get("usage"):
        for key in ("prompt_tokens", "completion_tokens"):
            meta[key] = obj["usage"].get(key)
    reply = ""
    for choice in obj.get("choices", []):
        if choice.get("finish_reason"):
            stop = choice["finish_reason"]
            meta["stop"] = stop if stop in ("stop", "length", "tool_calls") else "other"
        reply += (choice.get("delta") or {}).get("content") or ""
    return reply


class Tap(httpx.AsyncByteStream):
    def __init__(self, inner: httpx.AsyncByteStream, meta: Row):
        self.inner = inner
        self.meta = meta

    async def __aiter__(self) -> AsyncIterator[bytes]:
        buf = b""
        text = ""
        async for piece in self.inner:
            buf += piece
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text += parse_line(line.decode(), self.meta)
            self.meta["raw_reply"] = sha(text)
            yield piece

    async def aclose(self) -> None:
        await self.inner.aclose()


@contextmanager
def observe(prompt: str, matched: bool, meta: Row) -> Iterator[None]:
    # This hook exists only in the single-episode-at-a-time benchmark child.
    # Authorization, reservations and all admission checks precede transport.
    original = httpx.AsyncClient.send

    async def send(client: httpx.AsyncClient, request: httpx.Request, **kw: Any) -> httpx.Response:
        if str(request.url) != ENDPOINT:
            return await original(client, request, **kw)
        body = json.loads(request.content)
        if body.get("model") != MODEL:
            raise ValueError("unexpected model")
        info = metadata(body, prompt)
        meta["assembled"] = info
        if matched:
            if body.get("tools") or not info["full_user_present"] or body.get("max_tokens", 0) < 64:
                raise ValueError("ineligible matched request")
            body = canonical(prompt)
            request = client.build_request("POST", ENDPOINT, json=body)
        meta["wire"] = metadata(body, prompt)
        response = await original(client, request, **kw)
        meta["http"] = response.status_code
        if response.status_code == 200 and isinstance(response.stream, httpx.AsyncByteStream):
            response.stream = Tap(response.stream, meta)
        return response

    with patch.object(httpx.AsyncClient, "send", send):
        yield


def matched_direct(client: httpx.Client, prompt: str, meta: Row) -> Row:
    body = canonical(prompt)
    meta["wire"] = metadata(body, prompt)
    with client.stream("POST", ENDPOINT, json=body) as response:
        meta["http"] = response.status_code
        response.raise_for_status()
        reply = "".join(parse_line(line, meta) for line in response.iter_lines())
    if not meta.get("stop"):
        raise ValueError("missing stop")
    return dict(text=reply, calls=1, tools=0, error=None)


def classify(probe: Probe, reply: str, error: str | None, meta: Row) -> str:
    if error:
        if error in {"usage_overrun", "context_limit", "budget_exhausted"}:
            return error
        if "timeout" in error.lower():
            return "timeout"
        if "tool" in error.lower():
            return "tool_selection"
        return (
            "provider_failure"
            if "provider" in error.lower() or meta.get("http", 200) >= 400
            else "unknown"
        )
    if meta.get("wire", {}).get("full_user_present") is False:
        return "input_changed"
    if meta.get("stop") == "length":
        return "output_truncated"
    if score(probe, reply):
        return "exact"
    # Secondary metric permits only a single unambiguous fenced literal or terminal period.
    if re.fullmatch(
        r"(?:\x60" + re.escape(probe.answer) + r"\x60|" + re.escape(probe.answer) + r"\.)",
        reply.strip(),
        re.I,
    ):
        return "format_only"
    if meta.get("raw_reply") and meta["raw_reply"] != sha(reply):
        return "runtime_changed"
    return "other_miss"


def trial(client: httpx.Client, ask: Ask, route: str, protocol: str, probe: Probe) -> Row:
    meta: Row = {}
    start = time.monotonic()
    try:
        if route == "direct":
            row = (
                matched_direct(client, probe.prompt, meta)
                if protocol == "matched"
                else direct(client, probe.prompt)
            )
        else:
            with observe(probe.prompt, protocol == "matched", meta):
                row = ask(probe.prompt)
        reply = row.pop("text")
    except (ValueError, TimeoutError, KeyError, RuntimeError, httpx.HTTPError) as exc:
        row = dict(error=type(exc).__name__)
        if isinstance(exc, httpx.HTTPStatusError):
            meta["http"] = exc.response.status_code
        reply = ""
    elapsed = round((time.monotonic() - start) * 1000, 2)
    outcome = classify(probe, reply, row.get("error"), meta)
    return dict(
        **row,
        protocol=protocol,
        route=route,
        probe=probe.name,
        wall_ms=elapsed,
        observation=meta,
        reply_sha256=sha(reply),
        exact=not row.get("error") and score(probe, reply),
        category=outcome,
    )


def order(i: int) -> tuple[str, ...]:
    j = i % 3
    return ROUTES[j:] + ROUTES[:j]


def child(folder: Path, mode: str, limit: int) -> int:
    from .live_broker import serve

    with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=90) as client:
        verify(client)
        info = client.post("/api/show", json={"model": MODEL}).raise_for_status().json()
        direct(client, "Say hello in one word.")

        def placement() -> Row:
            models = client.get("/api/ps").raise_for_status().json()["models"]
            if (
                len(models) != 1
                or models[0]["name"] != MODEL + ":latest"
                or models[0]["context_length"] != 4096
            ):
                raise RuntimeError("conflicting model placement")
            return dict(context=models[0]["context_length"], vram=models[0]["size_vram"])

        location = placement()
        manifest = dict(
            digest=DIGEST,
            quant=info["details"]["quantization_level"],
            template=sha(info["template"]),
            placement=location,
            mode=mode,
            limit=limit,
        )
        (folder / "config.json").write_text(json.dumps(manifest), encoding="utf8")
        with (
            serve(False) as broker,
            serve(True) as hermes,
            (folder / "trace.jsonl").open("x", encoding="utf8") as out,
        ):
            calls: dict[str, Ask] = {
                "direct": lambda s: direct(client, s),
                "broker": broker,
                "hermes": hermes,
            }

            def save(row: Row) -> None:
                if placement() != location:
                    raise RuntimeError("placement changed")
                print(json.dumps(row), file=out, flush=True)

            if mode == "sandbox":
                from .sandbox import TASKS, run_task

                for i, task in enumerate(TASKS[:limit]):
                    for route in order(i):
                        save(run_task(task, calls[route], route=route))
            else:
                cases = {"panel": PANEL, "long": PROBES[25:30], "all": PROBES}[mode][:limit]
                for repeat in range(3 if mode != "long" else 1):
                    for i, probe in enumerate(cases):
                        for protocol in (
                            ("native", "matched") if (i + repeat) % 2 else ("matched", "native")
                        ):
                            if mode == "long" and protocol == "matched":
                                continue
                            for route in order(i + repeat):
                                row = trial(client, calls[route], route, protocol, probe)
                                save(dict(row, repeat=repeat))
        verify(client)
    return 0


def paired(rows: list[Row], route: str, metric: str) -> Row:
    groups: dict[str, list[float]] = {}
    by_id = {(r["probe"], r["repeat"], r["route"]): r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("duplicate row")
    for probe, rep, r in by_id:
        if r != "direct":
            continue
        other = by_id[probe, rep, route]
        baseline = by_id[probe, rep, r]
        groups.setdefault(probe, []).append(float(other[metric]) - float(baseline[metric]))
    if len(groups) * 3 != len(rows) or any(len(group) != 1 for group in groups.values()):
        if any(len(group) != 3 for group in groups.values()) or len(groups) * 9 != len(rows):
            raise ValueError("unpaired data")
    means = [statistics.mean(group) for group in groups.values()]
    rng = random.Random(42)
    sample = sorted(statistics.mean(rng.choices(means, k=len(means))) for _ in range(2000))
    return dict(
        mean=round(statistics.mean(means), 4),
        interval=[round(sample[50], 4), round(sample[1949], 4)],
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["panel", "long", "all", "sandbox"])
    parser.add_argument("--limit", type=int, default=50, choices=range(1, 51))
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="p3-" + args.mode + "-", dir=RESULTS))
    print(folder.name, flush=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LOCALAPPDATA", "SYSTEMDRIVE", "COMSPEC"}
    }
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", USERPROFILE=str(folder), HOME=str(folder))
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "benchmarks.experiment",
            args.mode,
            str(args.limit),
            folder.name,
            "worker",
        ],
        env=env,
        cwd=RESULTS.parents[1],
        timeout=360 + args.limit * 2100,
    ).returncode


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[-1] == "worker":
        mode, limit, name = sys.argv[1:4]
        path = (RESULTS / name).resolve(strict=True)
        if (
            path.parent != RESULTS.resolve()
            or not name.startswith("p3-" + mode + "-")
            or not 1 <= int(limit) <= 50
            or Path.home().resolve() != path
        ):
            raise SystemExit("invalid worker")
        raise SystemExit(child(path, mode, int(limit)))
    raise SystemExit(main())
