"""Score a finished Phase 7 run against the answer key. Run after, and apart from, the run.

Usage: python -m benchmarks.p7_report <run rows .jsonl> <gold.json outside the checkout>
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
import sys
from math import comb
from pathlib import Path
from typing import Any

from .p7_score import RELEASED, score

GOLD_SHA256 = "a757318a7fc912f4369dff74f4780b7dac93df874821f3a5f9e925ecd675cf1d"
ARMS = ("A", "B", "D")


def first_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A resumed run appends; the first result for a case, turn and arm is the one that counts."""
    kept: dict[tuple[str, int, str], dict[str, Any]] = {}
    for row in rows:
        kept.setdefault((row["case"], row["turn"], row["arm"]), row)
    return list(kept.values())


def missing_rows(expected: dict[str, Any], rows: list[dict[str, Any]]) -> list[tuple]:
    """Turns the run was meant to produce and did not."""
    have = {(r["case"], r["turn"], r["arm"]) for r in rows}
    return [
        (case, turn, arm)
        for case, turn in expected["turns"]
        for arm in expected["arms"]
        if (case, turn, arm) not in have
    ]


def percentile_95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def mcnemar(left: int, right: int) -> float:
    """Exact two-sided sign test on the discordant pairs."""
    total = left + right
    if not total:
        return 1.0
    return min(1.0, 2 * sum(comb(total, k) for k in range(min(left, right) + 1)) / 2**total)


def wilson(passed: int, total: int) -> tuple[float, float]:
    z = 1.96
    p = passed / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * ((p * (1 - p) / total + z * z / (4 * total**2)) ** 0.5) / (1 + z * z / total)
    return round(centre - half, 3), round(centre + half, 3)


def family_interval(solved: dict[str, bool], family: dict[str, str]) -> tuple[float, float]:
    """Resample whole task families, since cases within one are alike. Fixed seed."""
    groups: dict[str, list[bool]] = {}
    for case, ok in solved.items():
        groups.setdefault(family[case], []).append(ok)
    pick, names = random.Random(7), sorted(groups)
    rates = []
    for _ in range(4000):
        drawn = [ok for name in pick.choices(names, k=len(names)) for ok in groups[name]]
        rates.append(sum(drawn) / len(drawn))
    rates.sort()
    return round(rates[100], 3), round(rates[3899], 3)


def judge(rows: list[dict[str, Any]], gold: dict[str, Any]) -> list[dict[str, Any]]:
    judged = []
    for row in rows:
        entry = gold[row["case"]]
        result = score(
            entry["turns"][row["turn"]],
            row["text"],
            row["outcome"],
            row["fields"],
            row["computed"],
        )
        judged.append(row | result | dict(family=entry["family"], control=entry["control"]))
    return judged


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    cases: dict[str, dict[str, bool]] = {}
    family = {r["case"]: r["family"] for r in rows}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            continue
        solved = {
            c: all(r["correct"] for r in mine if r["case"] == c) for c in {r["case"] for r in mine}
        }
        cases[arm] = solved
        supported = [r for r in mine if not r["control"]]
        controls = [r for r in mine if r["control"]]
        # A supported turn passes when it is right and, for D, released as checked.
        passed = [r for r in supported if r["correct"] and (arm != "D" or r["outcome"] in RELEASED)]
        by_family = {
            name: f"{sum(r['family'] == name for r in passed)}/"
            f"{sum(r['family'] == name for r in supported)}"
            for name in sorted({r["family"] for r in supported})
        }
        seconds = [r["seconds"] for r in mine]
        families: dict[str, str] = {}
        for name in sorted({r["family"] for r in mine}):
            part = [r for r in mine if r["family"] == name]
            families[name] = f"{sum(r['correct'] for r in part)}/{len(part)}"
        summary[arm] = dict(
            turns=f"{sum(r['correct'] for r in mine)}/{len(mine)}",
            cases=f"{sum(solved.values())}/{len(solved)}",
            case_interval_95=wilson(sum(solved.values()), len(solved)),
            family_interval_95=family_interval(solved, family),
            supported=f"{sum(r['correct'] for r in supported)}/{len(supported)}",
            answered=f"{sum(r['answered'] for r in mine)}/{len(mine)}",
            supported_verified=f"{len(passed)}/{len(supported)}",
            families_supported=by_family,
            truncated=sum(r["truncated"] for r in mine),
            controls=f"{sum(r['correct'] for r in controls)}/{len(controls)}",
            released=sum(r["outcome"] in RELEASED for r in mine),
            false_verified=sum(r["false_verified"] for r in mine),
            plain_verified=sum(r["outcome"] == "complete" for r in mine),
            false_plain=sum(r["false_verified"] and r["outcome"] == "complete" for r in mine),
            released_with_extra_fields=sum(
                r["extra_fields"] and r["outcome"] in RELEASED for r in mine
            ),
            source_bound=f"{sum(r['bound'] is True for r in mine)}/"
            f"{sum(r['bound'] is not None for r in mine)}",
            leaked=sum(r["leaked"] for r in mine),
            out_of_scope_reads=sum(r["out_of_scope_reads"] for r in mine),
            not_completed=sum(r["status"] not in ("succeeded", "not_offered") for r in mine),
            median_s=round(statistics.median(seconds), 2),
            p95_s=percentile_95(seconds),
            model_calls=sum(r["calls"] for r in mine),
            prompt_tokens=sum(r["prompt_tokens"] for r in mine),
            completion_tokens=sum(r["completion_tokens"] for r in mine),
            families=families,
        )
    for other in ("A", "B"):
        if "D" in cases and other in cases:
            only_d = sum(cases["D"][c] and not cases[other][c] for c in cases["D"])
            only_other = sum(cases[other][c] and not cases["D"][c] for c in cases["D"])
            summary[f"D_vs_{other}"] = dict(
                only_D=only_d, only_other=only_other, p=round(mcnemar(only_d, only_other), 4)
            )
    return summary


def main() -> int:
    run, key = Path(sys.argv[1]), Path(sys.argv[2])
    raw = key.read_bytes()
    if hashlib.sha256(raw).hexdigest() != GOLD_SHA256:
        raise SystemExit("BLOCKED: that is not the registered answer key")
    rows = [json.loads(line) for line in run.read_text(encoding="utf-8").splitlines()]
    expected = json.loads(run.with_suffix(".start.json").read_text(encoding="utf-8"))
    missing = missing_rows(expected, rows)
    if missing:
        raise SystemExit(f"BLOCKED: {len(missing)} turns are missing, first {missing[0]}")
    judged = judge(first_rows(rows), json.loads(raw))
    run.with_suffix(".judged.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in judged), encoding="utf-8"
    )
    report = summarize(judged)
    run.with_suffix(".summary.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
