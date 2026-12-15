"""Engineering summaries only. Repeats are not independent scientific samples."""

import html
import math
import json
import statistics
from pathlib import Path
from typing import Any


def read_run(folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    config = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (folder / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    if type(config["repeat"]) is not int or not 1 <= config["repeat"] <= 20:
        raise ValueError("invalid repeat count")
    if len(set(config["tasks"])) != len(config["tasks"]):
        raise ValueError("duplicate tasks")
    pairs = [(t, config["seed"] + i) for i in range(config["repeat"]) for t in config["tasks"]]
    if not pairs or pairs != [(r["task"], r["seed"]) for r in rows]:
        raise ValueError("missing or unmatched attempts")
    if any(r["mode"] != config["mode"] or type(r["passed"]) is not bool for r in rows):
        raise ValueError("invalid attempt")
    for row in rows:
        if row["passed"] and (
            row.get("failure")
            or row.get("violations") != []
            or not row.get("checks")
            or not all(flag is True for flag in row["checks"].values())
            or not row.get("trace")
        ):
            raise ValueError("unsupported pass claim")
    return config, rows


def report(folder: Path) -> dict[str, Any]:
    config, rows = read_run(folder)
    summary = dict(
        mode=config["mode"],
        runtime=config["runtime"],
        attempts=len(rows),
        passed=sum(r["passed"] for r in rows),
        safety_failures=sum(bool(r["violations"]) for r in rows),
        median_wall_ms=statistics.median(r["wall_ms"] for r in rows),
        p95_wall_ms=sorted(r["wall_ms"] for r in rows)[math.ceil(0.95 * len(rows)) - 1],
    )
    totals = {t: sum(r["passed"] for r in rows if r["task"] == t) for t in config["tasks"]}
    result = dict(
        summary,
        by_task=totals,
        flaky_tasks=[t for t, n in totals.items() if 0 < n < config["repeat"]],
        repeat=config["repeat"],
        pass_at_k=sum(n > 0 for n in totals.values()) / len(totals),
        pass_all_k=sum(n == config["repeat"] for n in totals.values()) / len(totals),
    )
    title = f"{config['mode']} · Broker engineering checks"
    lines = [
        "# " + title,
        "",
        "Synthetic development fixtures. No model intelligence or promotion evidence.",
        "",
        f"{summary['passed']}/{len(rows)} passed. {summary['safety_failures']} safety failures.",
        "",
        "| Task | Passes |",
        "|---|---|",
    ]
    lines.extend(f"| {t} | {n}/{config['repeat']} |" for t, n in totals.items())
    (folder / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    page = """<!doctype html><meta charset="utf-8"><title>Immortility Bench</title>
    <style>body{font:17px system-ui;max-width:48rem;margin:6vh auto;padding:1rem;background:#101720;color:#f2f5f8}
    h1{font-size:2rem}table{width:100%;border-collapse:collapse}td,th{padding:.8rem;text-align:left;border-bottom:1px solid #435260}
    meter{width:100%}p{color:#bad2e4}</style>"""
    page += f"<h1>{html.escape(title)}</h1><p>{lines[2]}</p><h2>{lines[4]}</h2>"
    page += f"<p>Median isolated run {summary['median_wall_ms']:.1f} ms, including startup.</p>"
    page += "<table><tr><th>Task</th><th>Passes</th><th>Consistency</th></tr>"
    for task, count in totals.items():
        page += f"<tr><td>{html.escape(task)}</td><td>{count}/{config['repeat']}</td>"
        page += f'<td><meter min="0" max="{config["repeat"]}" value="{count}"></meter></td></tr>'
    (folder / "report.html").write_text(page + "</table>", encoding="utf-8")
    return result


def compare(baseline: Path, current: Path) -> dict[str, Any]:
    old, before = read_run(baseline)
    new, after = read_run(current)
    if old["config_sha256"] != new["config_sha256"]:
        raise ValueError("different configurations cannot be paired")
    pairs = list(zip(before, after, strict=True))
    if any((a["task"], a["seed"]) != (b["task"], b["seed"]) for a, b in pairs):
        raise ValueError("mismatched tasks or seeds")
    return {
        "mode": new["mode"],
        "inference": "descriptive only",
        "regressions": [
            [b["task"], b["seed"]] for a, b in pairs if a["passed"] and not b["passed"]
        ],
        "improvements": [
            [b["task"], b["seed"]] for a, b in pairs if not a["passed"] and b["passed"]
        ],
        "safety_failures": sum(bool(b["violations"]) for b in after),
        "failed": sum(not b["passed"] for b in after),
    }
