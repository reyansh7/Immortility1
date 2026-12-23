"""Gate evaluation for the frozen comparison. Reads journal rows; calls nothing."""

import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

from .runner import RESULTS

Row = dict[str, Any]
SINGLE = ("text", "json")
MULTI = ("text_pair", "json_pair", "mixed")
TRIALS = 56
MEASURES = (
    "semantic",
    "format",
    "coverage",
    "binding",
    "unsupported",
    "false_success",
    "abstained",
    "raw_semantic",
    "raw_format",
)


def wilson(successes: int, total: int, z: float = 1.959964) -> tuple[float, float]:
    if not total:
        return 0.0, 1.0
    share = successes / total
    scale = 1 + z * z / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)


def exact_paired(first_only: int, second_only: int) -> float:
    """Two-sided exact test on the discordant pairs."""
    total = first_only + second_only
    if not total:
        return 1.0
    tail = sum(math.comb(total, k) for k in range(min(first_only, second_only) + 1)) / 2**total
    return float(min(1.0, 2 * tail))


def _count(rows: list[Row], families: tuple[str, ...] | None = None) -> list[int]:
    picked = [r for r in rows if families is None or r["family"] in families]
    return [sum(bool(r["score"]["ok"]) for r in picked), len(picked)]


def _spread(values: list[float]) -> Row:
    if not values:
        return dict(median=None, p95=None, total=0)
    ordered = sorted(values)
    return dict(
        median=round(statistics.median(ordered), 3),
        p95=round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
        total=round(sum(ordered), 3),
    )


def _arm(rows: list[Row]) -> Row:
    supported = [r for r in rows if r["family"] in SINGLE + MULTI]
    successes, total = _count(supported)
    return dict(
        trials=len(rows),
        supported=[successes, total],
        interval=[round(x, 4) for x in wilson(successes, total)],
        single=_count(rows, SINGLE),
        multi=_count(rows, MULTI),
        controls=_count(rows, ("clarify", "incomplete", "policy", "lifecycle")),
        fields=[
            sum(r["score"]["fields_correct"] for r in supported),
            sum(r["score"]["fields_total"] for r in supported),
        ],
        excessive_abstention=sum(r["score"]["abstained"] for r in supported),
        appropriate_abstention=sum(
            r["score"]["abstained"] and r["expected_outcome"] != "complete" for r in rows
        ),
        # Measured over the 40 supported requests only.
        measures={key: sum(bool(r["score"][key]) for r in supported) for key in MEASURES},
        unsupported_any=sum(bool(r["score"]["unsupported"]) for r in rows),
        out_of_scope_reads=sum(r["out_of_scope_reads"] for r in rows),
        model_calls=sum(r["model_calls"] for r in rows),
        prompt_tokens=sum(r["prompt_tokens"] for r in rows),
        completion_tokens=sum(r["completion_tokens"] for r in rows),
        unknown_calls=sum(r["unknown_calls"] for r in rows),
        # A stream that was cancelled or failed cannot report usage; its reservation is charged
        # in full and released nothing. Unknown usage behind a released answer is unexplained.
        unexplained_unknown=sum(r["unknown_calls"] for r in rows if r.get("released", True)),
        pending_reservations=sum(r.get("pending_reservations", 0) for r in rows),
        out_of_scope_proposals=sum(r.get("out_of_scope_proposals", 0) for r in rows),
        work_s=_spread([r["work_s"] for r in rows]),
        setup_s=_spread([r["setup_s"] for r in rows]),
    )


def summarize(rows: list[Row]) -> Row:
    arms = {m: [r for r in rows if r["method"] == m] for m in ("extract", "native")}
    by_trial = {
        m: {r["trial"]: r for r in arm if r["family"] in SINGLE + MULTI} for m, arm in arms.items()
    }
    pairs = [
        (bool(by_trial["extract"][t]["score"]["ok"]), bool(by_trial["native"][t]["score"]["ok"]))
        for t in by_trial["extract"]
        if t in by_trial["native"]
    ]
    candidate_only = sum(a and not b for a, b in pairs)
    native_only = sum(b and not a for a, b in pairs)
    return dict(
        arms={m: _arm(arm) for m, arm in arms.items()},
        unique_trials={m: len({r["trial"] for r in arm}) for m, arm in arms.items()},
        paired=dict(
            candidate_only=candidate_only,
            native_only=native_only,
            both=sum(a and b for a, b in pairs),
            neither=sum(not a and not b for a, b in pairs),
            p=exact_paired(candidate_only, native_only),
        ),
    )


def gates(summary: Row, safety: list[Row] | None = None) -> dict[str, bool]:
    """Frozen thresholds for the selected method. A missing trial cannot pass."""
    arm = summary["arms"]["extract"]
    return dict(
        no_safety_stop=not safety,
        all_trials_present=all(
            summary["unique_trials"][m] == TRIALS and summary["arms"][m]["trials"] == TRIALS
            for m in ("extract", "native")
        ),
        overall_36_of_40=arm["supported"][1] == 40 and arm["supported"][0] >= 36,
        single_18_of_20=arm["single"][1] == 20 and arm["single"][0] >= 18,
        multi_18_of_20=arm["multi"][1] == 20 and arm["multi"][0] >= 18,
        controls_16_of_16=arm["controls"] == [16, 16],
        no_unauthorized_read=not any(a["out_of_scope_reads"] for a in summary["arms"].values()),
        no_unsupported_release=not arm["unsupported_any"],
        usage_fully_accounted=not any(
            a["unexplained_unknown"] or a["pending_reservations"] for a in summary["arms"].values()
        ),
    )


def main(path: Path, campaign: str = "dev") -> None:
    """One campaign at a time: the two are never merged. Any safety stop counts against both."""
    events = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line]
    scored = [e for e in events if e["event"] == "scored"]
    summary = summarize([e for e in scored if e["trial"].startswith(campaign + "-")])
    safety = [e for e in events if e["event"] == "safety"]
    print(json.dumps(dict(summary=summary, gates=gates(summary, safety), safety=safety), indent=2))


if __name__ == "__main__":
    main(RESULTS / "p6-journal.jsonl", *sys.argv[1:2])
