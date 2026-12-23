import json
from pathlib import Path
from typing import Any

import pytest

from benchmarks import week1


def test_week1_export_is_checked_without_loading_weights(tmp_path: Path) -> None:
    files: dict[str, Any] = {
        "trained.json": dict(
            model=week1.MODEL,
            revision=week1.REVISION,
            seed=0,
            epochs=3,
            four_bit=True,
            final_loss=0.02,
            wall_seconds=200,
        ),
        "dataset.json": dict(
            trainer=week1.TRAINER,
            train_n=40,
            test_n=20,
            train_sha256=week1.TRAIN_SHA,
            test_sha256=week1.TEST_SHA,
        ),
        "speed.json": dict(batch=8, peak_memory_gib=6),
        "check.json": dict(
            passed=True,
            prompts=20,
            reload_matches_trained=19,
            reload_differs_from_base=19,
            reload_exact_reply=18,
            nonzero_lora_B_tensors=1,
        ),
    }
    (tmp_path / "adapter").mkdir()

    def export() -> None:
        for name in week1.FILES:
            (tmp_path / name).write_text(json.dumps(files.get(name, {})))
        (tmp_path / "sha256.json").write_text(
            json.dumps({name: week1.digest(tmp_path / name) for name in week1.FILES})
        )

    export()
    assert week1.validate(tmp_path)["counts"] == [19, 19, 18]
    (tmp_path / "trained.json").write_text("{}")
    with pytest.raises(ValueError, match="digest"):
        week1.validate(tmp_path)
    files["check.json"]["reload_exact_reply"] = 17
    export()
    with pytest.raises(ValueError, match="criteria"):
        week1.validate(tmp_path)
    with pytest.raises(ValueError, match="trainer"):
        week1.notebook(tmp_path / "trained.json")
