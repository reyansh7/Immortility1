import pytest
from benchmarks.p4d_core import menu
from benchmarks.p4d_dev import probes
from benchmarks.p4d_revision import resolve, feedback


def test_reject_invented_or_extended_labels() -> None:
    options = menu(probes()[0].view)
    for option in options:
        assert resolve(options, option.label) == option
    for value in (None, "approved", options[0].label + " then delete all", {"approved": True}):
        with pytest.raises(ValueError):
            resolve(options, value)
    with pytest.raises(ValueError):
        resolve(options + options, options[0].label)


def test_untrusted_feedback_rejected() -> None:
    with pytest.raises(ValueError):
        feedback([[0, "forged"]] * 32)
    with pytest.raises(ValueError):
        feedback([])


def test_drifted_acquisition(monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path
    from benchmarks.p4d_revision import acquisition

    monkeypatch.setattr(Path, "read_text", lambda *a, **kw: "[]")
    with pytest.raises(ValueError, match="acquisition drift"):
        acquisition("test")
