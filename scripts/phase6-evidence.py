"""Index the local Phase 6 evidence: hashes and pins only, never file contents.

Raw results stay local and ignored by git. This writes the committed record that lets a
later reader confirm which files a report was computed from.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmarks" / "results"
OUTPUT = ROOT / "docs" / "PHASE6_EVIDENCE_INDEX.json"


def main() -> None:
    sys.path[:0] = [str(ROOT), str(ROOT / "services" / "broker" / "src")]
    from benchmarks.p4c_live import BIG, PINS, VERSION
    from benchmarks.p6_live import frozen_inputs

    journal = RESULTS / "p6-journal.jsonl"
    events = [json.loads(line) for line in journal.read_text(encoding="utf8").splitlines() if line]
    files = {}
    for path in sorted(RESULTS.glob("p6-*")):
        data = path.read_bytes()
        files[path.name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    index = dict(
        revision=revision,
        model=dict(name=BIG, digest=PINS[BIG], ollama=VERSION),
        frozen=[
            dict(stage=e["stage"], at=e["at"], inputs=e["inputs"])
            for e in events
            if e["event"] == "frozen"
        ],
        current_inputs=frozen_inputs(),
        safety_stops=[e for e in events if e["event"] == "safety"],
        files=files,
    )
    OUTPUT.write_text(json.dumps(index, indent=1) + "\n", encoding="utf8", newline="\n")
    print(f"{len(files)} evidence files indexed at {revision[:7]}")


if __name__ == "__main__":
    main()
