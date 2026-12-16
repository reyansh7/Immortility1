from pathlib import Path
from typing import Any

import httpx
import pytest

from benchmarks import live
from benchmarks.dashboard import dashboard
from benchmarks.intelligence import PROBES, score


def test_probes_have_distinct_prompts_and_strict_answers() -> None:
    assert len(PROBES) == len({p.name for p in PROBES}) == len({p.prompt for p in PROBES}) == 50
    for probe in PROBES:
        assert score(probe, probe.answer.upper() + "\n")
        assert not score(probe, probe.answer + " and more")
    assert live.percentile([1, 3, 2], 0.95) == 3
    assert live.percentile([], 0.5) is None


def test_failed_requests_are_visible_and_private(tmp_path: Path) -> None:
    def fail(prompt: str) -> dict[str, Any]:
        raise TimeoutError("private")

    rows = live.measure(fail, 2, tmp_path)
    assert len(rows) == 1 and rows[0]["status"] == "FAILED" and not rows[0]["correct"]
    assert "private" not in (tmp_path / "trace.jsonl").read_text()


def test_unverified_local_digest_rejected() -> None:
    with httpx.Client(
        base_url=live.OLLAMA,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"models": [{"name": live.MODEL + ":latest", "digest": "unknown"}]}
            )
        ),
    ) as client:
        with pytest.raises(RuntimeError, match="unverified_local_model"):
            live.verify(client)


def test_dashboard_refuses_mixed_or_incomplete_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import nullcontext

    monkeypatch.setattr(live, "verify", lambda _: None)
    folders = []
    for mode in ("direct", "broker", "hermes"):

        def ask(prompt: str) -> dict[str, Any]:
            return dict(text="private", tools=0, calls=1, hermes_runs=int(mode == "hermes"))

        monkeypatch.setattr(live, "adapter", lambda *_: nullcontext(ask))
        folder = tmp_path / mode
        folder.mkdir()
        assert live.evaluate(mode, 50, folder) == 0
        folders.append(folder)
    assert "private" not in dashboard(folders)
    with pytest.raises(ValueError):
        dashboard(folders[::-1])
    (folders[0] / "trace.jsonl").write_text("")
    with pytest.raises(ValueError, match="Incomplete"):
        dashboard(folders)


def test_synthetic_retrieval_scoring() -> None:
    from benchmarks.recall import measure

    result = measure()
    assert result["queries"] == 8 and result["hits"] >= 4
    assert result["scope_errors"] == result["embedding_calls"] == 0
