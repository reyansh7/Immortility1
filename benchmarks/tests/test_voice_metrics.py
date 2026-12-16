from pathlib import Path

import pytest


def test_non_silent_wav_metrics_are_json_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import runpy
    import wave

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    script = Path(__file__).parents[2] / "scripts/voice-e2e-local.py"
    audio_stats = runpy.run_path(str(script))["audio_stats"]
    path = tmp_path / "speech.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes([0, 32]) * 16000)
    stats = audio_stats(path)
    assert json.loads(json.dumps(stats["peak_dbfs"] > -60)) is True
    assert stats["seconds"] == 1
