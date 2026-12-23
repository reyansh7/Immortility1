"""Compare full, ordered development runs. Do not extrapolate to unseen tasks."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .intelligence import PROBES
from .live import DIGEST, MODEL, percentile

MODES = ("direct", "broker", "hermes")


def read(folder: Path, mode: str) -> list[dict[str, Any]]:
    summary = json.loads((folder / "summary.json").read_text(encoding="utf8"))
    expected = hashlib.sha256(json.dumps(PROBES).encode()).hexdigest()
    if (summary["mode"], summary["model"], summary["digest"], summary["suite_sha256"]) != (
        mode,
        MODEL,
        DIGEST,
        expected,
    ):
        raise ValueError("Different runtime, model or development suite")
    rows = [
        json.loads(line)
        for line in (folder / "trace.jsonl").read_text(encoding="utf8").splitlines()
    ]
    if (
        [r["name"] for r in rows] != [p.name for p in PROBES]
        or summary["requested"] != len(rows)
        or summary["attempted"] != len(rows)
    ):
        raise ValueError("Incomplete or reordered trace")
    for r in rows:
        if type(r["correct"]) is not bool or r["status"] not in {"LIVE", "FAILED"}:
            raise ValueError("Invalid observation")
        if r["status"] == "LIVE":
            if (
                r.get("error")
                or r["calls"] < 1
                or r["tools"]
                or bool(r.get("hermes_runs")) != (mode == "hermes")
            ):
                raise ValueError("Unverified route")
        elif r["correct"] or not r.get("error"):
            raise ValueError("Invalid failure")
    if summary["correct"] != sum(r["correct"] for r in rows) or summary["status"] != (
        "FAILED" if any(r["status"] == "FAILED" for r in rows) else "LIVE"
    ):
        raise ValueError("Summary disagrees with observations")
    return rows


def dashboard(folders: list[Path]) -> str:
    runs = [read(folder, mode) for folder, mode in zip(folders, MODES, strict=True)]
    lines = [
        "# Local Qwen development dashboard",
        "",
        "50 public synthetic prompts per route. A miss means the entire trimmed answer did not match, ignoring case. Failed requests remain in the denominator. These are tool-free decisions. No CORE data, cloud inference or model promotion.",
        "",
        f"Model {MODEL} · SHA-256 {DIGEST}",
        "",
        "| Route | Exact | Failed | p50 / p95 ms | First delta p50 / p95 ms | Reported prompt / completion tokens | Rows with usage |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, rows in zip(MODES, runs, strict=True):
        timings = []
        for key in ("elapsed_ms", "first_delta_ms"):
            values = [r[key] for r in rows if r.get(key) is not None]
            timings.append(
                " / ".join(
                    str(round(x)) if x is not None else "n/a"
                    for x in (percentile(values, 0.50), percentile(values, 0.95))
                )
            )
        known = [
            r
            for r in rows
            if r.get("prompt_tokens") is not None and r.get("completion_tokens") is not None
        ]
        lines.append(
            f"| {mode} | {sum(r['correct'] for r in rows)} | {sum(r['status'] == 'FAILED' for r in rows)} | {' | '.join(timings)} | {sum(r['prompt_tokens'] for r in known)} / {sum(r['completion_tokens'] for r in known)} | {len(known)} |"
        )
    lines.extend(
        [
            "",
            "Direct uses Ollama streaming, seed 42 and temperature 0. Broker and Hermes use production route defaults, including their own context and sampling. First delta measures client receipt for direct and event creation for broker routes. Token sums exclude unknown usage. Local provider charges were $0. This single ordered run per route cannot establish a causal gain.",
            "",
            "| Prompt | Direct | Broker chat | Hermes via broker |",
            "|---|---:|---:|---:|",
        ]
    )
    for group in zip(*runs, strict=True):
        cells = []
        for row in group:
            result = (
                "failed" if row["status"] == "FAILED" else "exact" if row["correct"] else "miss"
            )
            cells.append(f"{result} · {round(row['elapsed_ms'])} ms")
        lines.append(f"| {group[0]['name']} | {' | '.join(cells)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs=3, type=Path, metavar="RUN")
    import sys

    sys.stdout.buffer.write(dashboard(parser.parse_args().runs).encode("utf-8"))
