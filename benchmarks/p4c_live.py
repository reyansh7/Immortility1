"""Local development only. No production runtime, automatic promotion or external endpoints."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from .grounded import grounded_ask
from .live import DIGEST, MODEL, Row
from .preflight import CONTEXT, MIN_RESIDENT, MIN_TPS, QUANT
from .runner import RESULTS
from .sandbox import run_task
from .sandbox_tasks import TASKS

BIG = MODEL + ":latest"
SMALL = "qwen3.5:2b-q4_K_M"
PINS = {BIG: DIGEST, SMALL: "1e2d21a4f03ab9e4a9c1976a4b7e88f21de61d65f2c5485d8fde8942be73f1e7"}
OPTIONS = dict(temperature=0, seed=42, num_ctx=CONTEXT)
VERSION = "0.40.22"


def sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=True).encode()).hexdigest()


def check_gpu(name: str, loaded: list[Row]) -> None:
    if len(loaded) != 1:
        raise RuntimeError("not exclusive")
    m = loaded[0]
    if (
        m["name"] != name
        or m["digest"] != PINS[name]
        or m["context_length"] != CONTEXT
        or m["size"] <= 0
        or m["size_vram"] / m["size"] < MIN_RESIDENT
    ):
        raise RuntimeError("unverified GPU placement")


class Session:
    def __init__(self, client: httpx.Client, name: str):
        self.client = client
        self.name = name
        self.calls: list[Row] = []
        self.limit = 128

    def get(self, path: str) -> Any:
        return self.client.get("/api/" + path).raise_for_status().json()

    def ask(self, prompt: str, fmt: dict[str, Any] | None = None) -> Row:
        request: Row = dict(
            model=self.name,
            stream=False,
            think=False,
            options=dict(**OPTIONS, num_predict=self.limit),
            messages=[dict(role="user", content=prompt)],
        )
        if fmt:
            request["format"] = fmt
        start = time.perf_counter()
        pending: Row = dict(request_sha=sha(request), prompt_tokens=None, completion_tokens=None)
        self.calls.append(pending)
        try:
            j = self.client.post("/api/chat", json=request).raise_for_status().json()
        finally:
            pending["ms"] = round(1000 * (time.perf_counter() - start), 3)
        ms = round((time.perf_counter() - start) * 1000, 3)
        if (
            j.get("model") != self.name
            or j["message"].get("tool_calls")
            or j["message"].get("thinking")
        ):
            raise RuntimeError("unexpected response")
        row = dict(
            text=j["message"]["content"],
            calls=1,
            prompt_tokens=j["prompt_eval_count"],
            completion_tokens=j["eval_count"],
            request_sha=sha(request),
            ms=ms,
            reason=j["done_reason"],
            decode_ns=j["eval_duration"],
            load_ns=j["load_duration"],
        )
        self.calls[-1] = row
        return row

    def placement(self) -> Row:
        models: list[Row] = self.get("ps")["models"]
        check_gpu(self.name, models)
        return models[0]


@contextmanager
def local(name: str) -> Iterator[tuple[Session, Row]]:
    with httpx.Client(base_url="http://127.0.0.1:11439", trust_env=False, timeout=360) as client:
        s = Session(client, name)
        if s.get("version")["version"] != VERSION or s.get("ps")["models"]:
            raise RuntimeError("wrong version or occupied")
        tag = next(t for t in s.get("tags")["models"] if t["name"] == name)
        show = client.post("/api/show", json=dict(model=name)).raise_for_status().json()
        if tag["digest"] != PINS[name] or show["details"]["quantization_level"] != QUANT:
            raise RuntimeError("wrong model")
        try:
            s.limit = 64
            warm = s.ask("Count from 1 to 60, separated by spaces.")
            card = s.placement()
            if (
                warm["decode_ns"] <= 0
                or warm["completion_tokens"] * 1e9 / warm["decode_ns"] < MIN_TPS
            ):
                raise RuntimeError("slow preflight")
            s.limit = 128
            s.calls.clear()
            yield (
                s,
                dict(
                    model=name,
                    digest=PINS[name],
                    version=VERSION,
                    options=OPTIONS,
                    quant=QUANT,
                    template_sha=sha(show.get("template")),
                    storage=tag["size"],
                    resident=card["size_vram"],
                    warm=warm,
                ),
            )
            s.placement()
        finally:
            client.post(
                "/api/chat", json=dict(model=name, messages=[], keep_alive=0)
            ).raise_for_status()


def record(s: Session, fn: Callable[[], Row]) -> Row:
    s.calls.clear()
    start = time.perf_counter()
    row = fn()
    ms = round(1000 * (time.perf_counter() - start), 3)
    if row.get("error") == "adapter_error":
        raise RuntimeError("adapter error")
    s.placement()
    return dict(row, api=s.calls.copy(), wall_ms=ms)


def order(s: Session) -> Iterator[Row]:
    cells = [(False, False), (True, False), (True, True), (False, True)]
    for i, t in enumerate(TASKS):
        k = i % 4
        for p, r in cells[k:] + cells[:k]:
            ask = grounded_ask(t, s.ask, request_first=p, required_first=r)
            row = record(s, lambda: run_task(t, ask))
            yield dict(row, properties_first=p, required_first=r)


def run(label: str, name: str, experiment: Callable[[Session], Iterator[Row]]) -> None:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"p4c-{label}-{name.split(':')[0]}-{time.time_ns()}.jsonl"
    print(path.name, flush=True)
    with local(name) as (s, meta), path.open("x", encoding="utf8") as out:
        meta["collector_sha"] = sha(
            [
                Path(__file__).with_name(f).read_text(encoding="utf8")
                for f in (
                    "p4c_live.py",
                    "p4c_study.py",
                    "semantic.py",
                    "grounded.py",
                    "semantic_dev.py",
                    "sandbox.py",
                    "sandbox_tasks.py",
                )
            ]
        )
        print(json.dumps(dict(meta=meta)), file=out, flush=True)
        i = 0
        try:
            for i, row in enumerate(experiment(s), 1):
                print(json.dumps(row), file=out, flush=True)
                s.calls.clear()
                if i % 40 == 0:
                    print(i, flush=True)
            s.placement()
        except (Exception, KeyboardInterrupt) as exc:
            print(
                json.dumps(dict(error_type=type(exc).__name__, api=s.calls)), file=out, flush=True
            )
            raise
        print(json.dumps(dict(end=i)), file=out, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=list(PINS))
    run("order", ap.parse_args().name, order)
