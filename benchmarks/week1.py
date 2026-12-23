"""Build a standalone notebook from the reviewed, synthetic-only CORE trainer."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

TRAINER = "edaee1914e14c79c56cdde5b409a1ba2ffecc5e4a554aeea919b4ba2863cf8b2"
TRAIN_SHA = "8d1ac6f889ab6dcaa50149c550bfd89c6f642eefb65f516e5a22b3c3ba54309d"
TEST_SHA = "43b56fd9ad99d59db7dfb8ca1c1659af02c876788b71b9d8bbac99bdeee68920"
MODEL = "Qwen/Qwen3.5-4B"
REVISION = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
PACKAGES = ["transformers==5.27.1", "peft==0.22.0", "accelerate==1.16.0", "bitsandbytes==0.51.0"]
FILES = (
    "trained.json",
    "check.json",
    "speed.json",
    "dataset.json",
    "adapter/adapter_config.json",
    "adapter/adapter_model.safetensors",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def notebook(source: Path) -> dict[str, Any]:
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != TRAINER:
        raise ValueError("Review the trainer revision before packaging")
    cells: list[dict[str, Any]] = []

    def add(body: str, markdown: bool = False) -> None:
        cells.append(
            dict(
                cell_type="markdown" if markdown else "code",
                metadata={},
                source=body.splitlines(True),
                **({} if markdown else dict(outputs=[], execution_count=None)),
            )
        )

    add(
        "# CORE Week 1 · synthetic round trip\nPrivate free GPU with internet. Run Setup then Train. Restart the kernel, preserve working files, run Setup then Check and Speed. Never attach user data. Stop on errors.",
        True,
    )
    add(f'''# Setup
import hashlib, json, pathlib, subprocess, sys, time
work = pathlib.Path("/kaggle/working")
src = work / "roundtrip.py"
out = work / "roundtrip-4b"
src.write_bytes({data!r})
assert hashlib.sha256(src.read_bytes()).hexdigest() == "{TRAINER}"
subprocess.run([sys.executable, "-m", "pip", "install", *{PACKAGES!r}], check=True, timeout=1200)
def run(stage, *args):
    subprocess.run([sys.executable, str(src), stage, "--out", str(out), *args], check=True, timeout=28800)
''')
    add(f'''# Train
import runpy
if out.exists():
    raise FileExistsError("Keep the old run. Start in a fresh working directory.")
api = runpy.run_path(str(src))
train = api["training_requests"]()
test = api["test_requests"]()
assert len(train)==40 and len(test)==20 and not set(test).intersection(x[0] for x in train)
def fingerprint(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
out.mkdir()
(out/"dataset.json").write_text(json.dumps(dict(trainer="{TRAINER}",train_n=len(train),test_n=len(test),
    train_sha256=fingerprint(train),test_sha256=fingerprint(list(zip(test,api["test_replies"]()))))))
run("train", "--model", "{MODEL}", "--revision", "{REVISION}", "--four-bit")
''')
    add("""# Check after restart and Setup
if "api" in globals():
    raise RuntimeError("Restart the kernel before checking")
run("check")
""")
    add(f"""# Speed and export
run("speed", "--batch", "8")
hashes = {{name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in {FILES!r}}}
(out/"sha256.json").write_text(json.dumps(hashes,indent=2))
print("Download roundtrip-4b including sha256.json")
""")
    return dict(
        nbformat=4,
        nbformat_minor=4,
        metadata=dict(kernelspec=dict(name="python3", display_name="Python 3", language="python")),
        cells=cells,
    )


def validate(root: Path) -> dict[str, Any]:
    def read(name: str) -> dict[str, Any]:
        value = json.loads((root / name).read_text(encoding="utf8"))
        if not isinstance(value, dict):
            raise ValueError("Expected object")
        return value

    for name in (*FILES, "sha256.json"):
        path = root / name
        maximum = 128 * 1024 * 1024 if name.endswith("safetensors") else 1024 * 1024
        if (
            not path.resolve(strict=True).is_relative_to(root.resolve())
            or not 0 < path.stat().st_size <= maximum
        ):
            raise ValueError("Invalid artifact")
    if read("sha256.json") != {name: digest(root / name) for name in FILES}:
        raise ValueError("Export digest mismatch")
    train, check, speed, dataset = [read(name) for name in FILES[:4]]
    if (train["model"], train["revision"], train["seed"], train["epochs"]) != (
        MODEL,
        REVISION,
        0,
        3,
    ) or train["four_bit"] is not True:
        raise ValueError("Wrong configuration")
    if (dataset["train_sha256"], dataset["test_sha256"]) != (TRAIN_SHA, TEST_SHA):
        raise ValueError("Wrong synthetic split")
    if (dataset["trainer"], dataset["train_n"], dataset["test_n"]) != (TRAINER, 40, 20) or speed[
        "batch"
    ] != 8:
        raise ValueError("Wrong protocol")
    if (
        not math.isfinite(train["final_loss"])
        or type(train["wall_seconds"]) not in (int, float)
        or type(speed["peak_memory_gib"]) not in (int, float)
        or not 0 < train["wall_seconds"] <= 28800
        or not 0 < speed["peak_memory_gib"] < 1000
    ):
        raise ValueError("Invalid telemetry")
    counts = [
        check[k]
        for k in ("reload_matches_trained", "reload_differs_from_base", "reload_exact_reply")
    ]
    if (
        check["passed"] is not True
        or check["prompts"] != 20
        or not all(
            type(n) is int and need <= n <= 20 for n, need in zip(counts, (19, 19, 18), strict=True)
        )
        or check["nonzero_lora_B_tensors"] <= 0
    ):
        raise ValueError("Round trip criteria failed")
    return dict(
        status="export_consistent",
        counts=counts,
        seconds=train["wall_seconds"],
        peak_gib=speed["peak_memory_gib"],
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    cmd = parser.add_subparsers(required=True, dest="command")
    build = cmd.add_parser("build")
    build.add_argument("source", type=Path)
    build.add_argument("output", type=Path)
    cmd.add_parser("verify").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        result = notebook(args.source)
        with args.output.open("x", encoding="utf8") as handle:
            json.dump(result, handle, indent=1)
        print(digest(args.output))
    else:
        print(json.dumps(validate(args.folder)))


if __name__ == "__main__":
    main()
