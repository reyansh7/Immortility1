"""One registered follow-up. Return a literal member of the same trusted menu."""

import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from .live import Row
from .p4c_live import Session, record, run
from .p4d_core import Choice, choose, menu
from .p4d_dev import training, probes
from .p4d_rank import Example, clean, learn, request
from .p4d_pilot import Gate, score


def resolve(options: tuple[Choice, ...], value: object) -> Choice:
    index = {x.label: x for x in options}
    if not isinstance(value, str) or len(index) != len(options) or value not in index:
        raise ValueError("unrecognized action string")
    return index[value]


def feedback(attempts: list[list[object]]) -> list[Example]:
    train = training()
    if len(attempts) != 2 * len(train):
        raise ValueError("incomplete acquisition")
    rows = []
    for j, pair in enumerate(attempts):
        i, key = pair
        if type(i) is not int or i != j // 2:
            raise ValueError("foreign attempt")
        rows.append((i, choose(train[i].view, key)))
    mem = learn(train, rows)
    clean(train, mem)
    if not {e.index for e in mem if e.good} & {e.index for e in mem if not e.good}:
        raise ValueError("no matched contrasts")
    return mem


def acquisition(model: str) -> Row:
    raw = (
        (Path(__file__).resolve().parents[1] / "docs/phase4d.evidence.json")
        .read_text(encoding="utf8")
        .encode()
    )
    if (
        hashlib.sha256(raw).hexdigest()
        != "7271a27f4b93a50571041f132bb9503e7d966e92d10e4cd361527084e166ce21"
    ):
        raise ValueError("acquisition drift")
    source: Row = next(x for x in json.loads(raw) if x["model"] == model)
    return source


def experiment(s: Session) -> Iterator[Row]:
    source = acquisition(s.name)
    mem = feedback(source["attempts"])
    gate = Gate(s)
    for i, t in enumerate(probes()):
        for alt in range(2 if i < 8 else 1):
            opts = menu(t.view, bool(alt))
            for arm in ("contrast", "frozen") if i % 2 else ("frozen", "contrast"):

                def decide() -> Row:
                    prompt, _, paired = request(t.view, opts, arm, mem if arm == "contrast" else [])
                    prefix, body = prompt.split("\n", 1)
                    prompt = (
                        prefix.replace("Pick the ID", "Pick the action string").replace(
                            "JSON id", "JSON action string"
                        )
                        + "\n"
                        + body
                    )
                    fmt = {"type": "string", "enum": sorted(c.label for c in opts)}
                    c = resolve(opts, json.loads(gate.call(prompt, fmt, 48)["text"]))
                    return dict(
                        score(t, c, arm + ("_alt" if alt else "")),
                        i=i,
                        mode=t.mode,
                        family=t.family,
                        paired=paired,
                        source=source["sha256"],
                        display=[x.id for x in opts],
                    )

                yield record(s, decide)


if __name__ == "__main__":
    run("literal", sys.argv[1], experiment)
