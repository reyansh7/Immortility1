"""Audit a complete development panel without discarding failed requests."""

import collections
import json
import statistics
import sys
from pathlib import Path

from .experiment import PANEL, ROUTES, paired
from .live import Row


def summarize(rows: list[Row], probes: list[str]) -> Row:
    expected = {
        (probe, rep, route, protocol)
        for probe in probes
        for rep in range(3)
        for route in ROUTES
        for protocol in ("native", "matched")
    }
    keys = {(r["probe"], r["repeat"], r["route"], r["protocol"]) for r in rows}
    if not expected or keys != expected or len(rows) != len(keys):
        raise ValueError("missing, duplicate or unexpected trial")
    report: Row = {}
    for protocol in ("native", "matched"):
        trials = [r for r in rows if r["protocol"] == protocol]
        section: Row = {}
        if protocol == "matched":
            complete = 0
            mismatches = 0
            for p in probes:
                for i in range(3):
                    group = [r for r in trials if r["probe"] == p and r["repeat"] == i]
                    hashes = {r["observation"].get("wire", {}).get("request_sha256") for r in group}
                    if len(hashes - {None}) > 1:
                        mismatches += 1
                    if None not in hashes and len(hashes) == 1:
                        complete += 1
            section["identical_requests"] = complete
            section["mismatches"] = mismatches
            section["fully_matched"] = complete == len(trials) // 3
        for route in ROUTES:
            subset = [r for r in trials if r["route"] == route]
            section[route] = dict(
                n=len(subset),
                exact=sum(r["exact"] for r in subset),
                errors=sum(bool(r.get("error")) for r in subset),
                categories=collections.Counter(r["category"] for r in subset),
                median_ms=statistics.median(r["wall_ms"] for r in subset),
                paired_vs_direct={key: paired(trials, route, key) for key in ("wall_ms", "exact")}
                if route != "direct"
                else {},
            )
        report[protocol] = section
    return report


if __name__ == "__main__":
    root = Path(sys.argv[1])
    cfg = json.loads((root / "config.json").read_text())
    if cfg["mode"] != "panel":
        raise SystemExit("expected a panel")
    rows = [json.loads(line) for line in (root / "trace.jsonl").read_text().splitlines()]
    print(json.dumps(summarize(rows, [p.name for p in PANEL[: cfg["limit"]]]), indent=2))
