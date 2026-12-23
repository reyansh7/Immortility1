"""Build an additive, private Kaggle probe. No GPU package is required to build."""

import argparse
import json
import math
import os
import statistics
import time
from pathlib import Path
from typing import Any

VERSION = "core-throughput-v2"
LENGTHS = ((256, 64), (1200, 128), (2000, 512))
REPEATS = 3


class Clock:
    """First generated token includes prefill, generation setup and token selection."""

    def __init__(self) -> None:
        self.first = 0.0
        self.tokens = 0

    def put(self, value: Any) -> None:
        if value.numel() == 1:
            if not self.tokens:
                self.first = time.perf_counter()
            self.tokens += 1

    def end(self) -> None:
        pass


def budget(seconds: float, step_seconds: float) -> dict[str, float]:
    if not all(math.isfinite(t) and t > 0 for t in (seconds, step_seconds)):
        raise ValueError("invalid timing")
    # One synthetic turn per episode, one 2000-token update per kept trajectory.
    return dict(
        single_run_hours=(5700 * seconds + 1500 * step_seconds) / 3600,
        secondary_hours=((24 * 5700 - 9 * 4000) * seconds + 24 * 1500 * step_seconds) / 3600,
    )


def measure(root: Path, w: Any) -> dict[str, Any]:
    """Only run against the same private working directory just produced by Speed."""
    os.environ.update(HF_HUB_OFFLINE="1", USE_HUB_KERNELS="NO")
    if w.digest(root / "roundtrip.py") != w.TRAINER:
        raise ValueError("trainer mismatch")
    out = root / "roundtrip-4b"
    w.validate(out)
    adapter = out / "adapter"
    if any(
        p.is_symlink()
        or not p.is_file()
        or p.name not in {"adapter_model.safetensors", "adapter_config.json", "README.md"}
        for p in adapter.iterdir()
    ):
        raise ValueError("unexpected adapter contents")
    config = json.loads((adapter / "adapter_config.json").read_text())
    if config["peft_type"] != "LORA" or config["base_model_name_or_path"] != w.MODEL:
        raise ValueError("wrong adapter")
    import roundtrip as trainer  # type: ignore[import-not-found]  # Kaggle working directory
    import torch
    import peft  # type: ignore[import-not-found]  # optional training environment

    versions = trainer._versions()
    record = json.loads((out / "trained.json").read_text())
    if versions != record["versions"] or any(
        f"{name}=={versions[name]}" != spec for spec in w.PACKAGES for name in [spec.split("==")[0]]
    ):
        raise ValueError("package drift")
    torch.manual_seed(0)
    tokenizer, model = trainer._load_base(w.MODEL, w.REVISION, True, "auto")
    source = "Read the following synthetic records and return a summary. " + "record 123. " * 2200
    samples = []

    def stamp() -> float:
        torch.cuda.synchronize()
        return time.perf_counter()

    def memory() -> dict[str, int]:
        return dict(
            allocated_peak_bytes=torch.cuda.max_memory_allocated(),
            reserved_peak_bytes=torch.cuda.max_memory_reserved(),
        )

    for arm in ("base", "trained"):
        if arm == "trained":
            model = peft.PeftModel.from_pretrained(model, str(adapter), is_trainable=True)
            model.train(False)
            active = [
                name
                for name, p in model.named_parameters()
                if "lora_B" in name
                and torch.isfinite(p).all().item()
                and p.detach().abs().sum().item() > 0
            ]
            if not active or trainer.layers_without_lora(active, model.config.num_hidden_layers):
                raise ValueError("inactive trained layers")
            replies, _ = trainer._generate(tokenizer, model, trainer.test_requests())
            if not trainer.compare(
                record["base"], record["trained"], replies, trainer.test_replies()
            )["passed"]:
                raise ValueError("failed trained-adapter positive control")
        for prompt, length in LENGTHS:
            for trial in range(REPEATS + 1):
                torch.cuda.reset_peak_memory_stats()
                started = stamp()
                ids = torch.tensor(
                    [trainer._prompt_ids(tokenizer, source)[:prompt]], device=model.device
                )
                clock = Clock()
                ready = stamp()
                with torch.no_grad():
                    output = model.generate(
                        input_ids=ids,
                        attention_mask=torch.ones_like(ids),
                        min_new_tokens=length,
                        max_new_tokens=length,
                        do_sample=False,
                        pad_token_id=tokenizer.eos_token_id,
                        streamer=clock,
                    )
                finished = stamp()
                tokenizer.decode(output[0, prompt:], skip_special_tokens=True)
                elapsed = stamp() - started
                if (
                    clock.tokens != length
                    or output.shape[1] != prompt + length
                    or not ready < clock.first < finished
                ):
                    raise ValueError("streamer timing mismatch")
                peak = memory()
                # Independent full-prompt forward. Outside the generation episode.
                with torch.no_grad():
                    start = stamp()
                    model(input_ids=ids, attention_mask=torch.ones_like(ids), use_cache=True)
                    prefill = stamp() - start
                if trial:
                    samples.append(
                        dict(
                            arm=arm,
                            trial=trial,
                            prompt=prompt,
                            new=length,
                            prefill_to_first_s=clock.first - ready,
                            decode_s=finished - clock.first,
                            decode_tokens_s=(length - 1) / (finished - clock.first),
                            episode_s=elapsed,
                            forward_prefill_s=prefill,
                            **peak,
                        )
                    )
                del output

    # Disposable in-memory updates after all generation. Never write weights.
    model.train()
    trainable = [p for name, p in model.named_parameters() if p.requires_grad and "lora_" in name]
    if not trainable or len(trainable) != sum(p.requires_grad for p in model.parameters()):
        raise ValueError("expected only trainable adapter parameters")
    optimizer = torch.optim.AdamW(trainable, lr=1e-4)
    ids = torch.tensor([trainer._prompt_ids(tokenizer, source)[:2000]], device=model.device)
    labels = ids.clone()
    labels[:, :1200] = trainer.IGNORE
    before = trainable[0].detach().clone()
    updates = []
    for trial in range(REPEATS + 1):
        torch.cuda.reset_peak_memory_stats()
        start = stamp()
        optimizer.zero_grad()
        loss = model(input_ids=ids, labels=labels, use_cache=False).loss
        if not torch.isfinite(loss):
            raise ValueError("nonfinite training loss")
        loss.backward()
        optimizer.step()
        elapsed = stamp() - start
        if trial:
            updates.append(
                dict(
                    trial=trial,
                    seconds=elapsed,
                    loss=loss.item(),
                    input_tokens_s=2000 / elapsed,
                    **memory(),
                )
            )
    if torch.equal(before, trainable[0]) or any(not torch.isfinite(p).all() for p in trainable):
        raise ValueError("invalid optimizer updates")
    med = statistics.median(u["seconds"] for u in updates)
    estimates = {
        str(length): budget(
            statistics.median(
                float(s["episode_s"])
                for s in samples
                if s["arm"] == "trained" and s["new"] == length
            ),
            med,
        )
        for _, length in LENGTHS
    }
    w.validate(out)
    return dict(
        version=VERSION,
        model=w.MODEL,
        revision=w.REVISION,
        gpu=torch.cuda.get_device_name(),
        adapter_sha256=w.digest(adapter / "adapter_model.safetensors"),
        versions=versions,
        batch=1,
        warmups_per_cell=1,
        generation=samples,
        updates=updates,
        single_turn_scenarios_by_output_length=estimates,
    )


def build(source: Path, target: Path) -> None:
    from benchmarks import week1

    notebook = week1.notebook(source)
    # Append only. Keep all four smoke cells byte-for-byte identical.
    body = f"""# Optional throughput v2 after successful Speed, in this same private session
for name, data in [("week1.py",{Path(week1.__file__).read_bytes()!r}),
                   ("research_probe.py",{Path(__file__).read_bytes()!r})]:
    with (work / name).open("xb") as f:
        f.write(data)
subprocess.run([sys.executable, str(work / "research_probe.py"), "measure"],
               cwd=work, check=True, timeout=3600)
print("Download core-throughput-v2.json separately")
"""
    notebook["cells"].append(
        dict(
            cell_type="code",
            metadata={},
            execution_count=None,
            outputs=[],
            source=body.splitlines(True),
        )
    )
    with target.open("x", encoding="utf8") as f:
        json.dump(notebook, f)


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build")
    builder.add_argument("trainer", type=Path)
    builder.add_argument("target", type=Path)
    commands.add_parser("measure")
    args = parser.parse_args()
    if args.command == "build":
        build(args.trainer, args.target)
        return
    root = Path("/kaggle/working")
    if os.name != "posix" or Path(__file__).resolve().parent != root:
        raise SystemExit("requires private Kaggle working directory")
    import week1  # type: ignore[import-not-found]  # notebook-local copy

    target = root / f"{VERSION}.json"
    if target.exists():
        raise FileExistsError(target)
    result = measure(root, week1)
    with target.open("x") as f:
        json.dump(result, f, allow_nan=False, indent=2)


if __name__ == "__main__":
    main()
