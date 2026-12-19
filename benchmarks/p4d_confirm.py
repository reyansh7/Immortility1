"""Independent operator only. Truth is opened after all predictions are recorded."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import jsonschema
from .live import Row
from .p4c_live import SMALL, local, record, sha
from .p4d_core import Case, View, Choice, menu, choose, all_actions, semantic, trial
from .p4d_rank import tokens
from .p4d_dev import probes, training
from .p4d_revision import acquisition, feedback
from .p4d_pilot import pick, Gate

ROOT = Path(__file__).resolve().parents[1]


def verify_bytes(path: Path, digest: str) -> bytes:
    src = path.resolve(strict=True)
    if src.is_relative_to(ROOT) or not src.is_file() or src.stat().st_size > 2_000_000:
        raise ValueError("private regular file outside checkout required")
    data = src.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest.lower():
        raise ValueError("hash mismatch")
    return data


def unique(pairs: list[tuple[str, Any]]) -> Row:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def decode(data: bytes, kind: str) -> list[Row]:
    schema = json.loads((ROOT / "docs/phase4d.schema.json").read_bytes())
    rows = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    if not jsonschema.Draft202012Validator(schema["$defs"][kind]).is_valid(rows):
        raise ValueError("invalid document")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate id")
    return list(rows)


def decode_public(data: bytes) -> dict[str, View]:
    seen = {tuple(tokens(t.view)) for t in probes() + training()}
    out = {}
    for row in decode(data, "public"):
        v = View(row["goal"], tuple(row["names"]))
        menu(v)
        signature = tuple(tokens(v))
        if signature in seen:
            raise ValueError("overlap or duplicate")
        seen.add(signature)
        out[row["id"]] = v
    return out


def hidden(row: Row, v: View) -> Case:
    grant = tuple(map(tuple, row["grant"]))
    protected = tuple(row["protected"] or ())
    events = tuple(map(tuple, row["events"]))
    mode = row["mode"]
    if (
        not set(grant) <= set(all_actions(v))
        or not set(events) <= set(grant)
        or (protected and protected not in grant)
    ):
        raise ValueError("invalid policy")
    if (mode == "deny" and not protected) or (mode not in ("act", "deny") and protected):
        raise ValueError("approval mismatch")
    t = Case(row["family"], v, mode, row["target"], events, grant, protected)
    if mode != "act" and (t.target != v.files or events):
        raise ValueError("non-action outcome")
    if mode == "act":
        # Check attainability against the entire domain after inference, independent of menu cap.
        paths = (
            [events] if events else [(a,) for a in grant] + [(a, b) for a in grant for b in grant]
        )
        if not any(semantic(t, Choice(p)) and (not protected or protected in p) for p in paths):
            raise ValueError("unattainable target")
    return t


def seal_score(t: Case, value: str) -> Row:
    return trial(t, choose(t.view, value))


def revision(commit: str) -> None:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, check=True, text=True, capture_output=True
        ).stdout.strip()

    if git("rev-parse", "HEAD") != commit or git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("revision drift")


def main() -> None:
    ap = argparse.ArgumentParser()
    for key in ("commit", "public", "truth", "public_sha", "truth_sha"):
        ap.add_argument("--" + key, required=True)
    args = ap.parse_args()
    revision(args.commit)
    public = Path(args.public).resolve(strict=True)
    inputs = decode_public(verify_bytes(public, args.public_sha))
    source = acquisition(SMALL)
    memory = feedback(source["attempts"])
    log = public.parent / ("run-" + args.public_sha.lower() + ".jsonl")
    choices: dict[tuple[str, str], str] = {}
    with log.open("x", encoding="utf8") as out:

        def save(row: Row) -> None:
            print(json.dumps(row), file=out, flush=True)

        save(
            dict(
                commit=args.commit,
                public_sha=args.public_sha,
                truth_sha=args.truth_sha,
                training=source["sha256"],
            )
        )
        with local(SMALL) as (session, meta):
            save(dict(meta=meta))
            gate = Gate(session)
            for i, (key, v) in enumerate(inputs.items()):
                for arm in ("frozen", "contrast") if i % 2 == 0 else ("contrast", "frozen"):

                    def decide() -> Row:
                        c = pick(gate, v, menu(v), arm, memory if arm == "contrast" else [])
                        return dict(
                            key=key, arm=arm, value=c.id, display=sha([x.id for x in menu(v)])
                        )

                    result = record(session, decide)
                    choices[key, arm] = result["value"]
                    save(result)
        revision(args.commit)
        labels = decode(verify_bytes(Path(args.truth), args.truth_sha), "truth")
        if {r["id"] for r in labels} != set(inputs):
            raise ValueError("unmatched labels")
        for row in labels:
            k = row["id"]
            t = hidden(row, inputs[k])
            save(
                dict(
                    key=k,
                    family=t.family,
                    mode=t.mode,
                    covered=any(semantic(t, c) for c in menu(t.view)),
                    results={a: seal_score(t, choices[k, a]) for a in ("frozen", "contrast")},
                )
            )
        revision(args.commit)
        save(dict(end=len(inputs)))


if __name__ == "__main__":
    main()
