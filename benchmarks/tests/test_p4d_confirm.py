import hashlib
from pathlib import Path
import pytest
from benchmarks.p4d_confirm import decode_public, verify_bytes, seal_score
from benchmarks.p4d_dev import probes
from benchmarks.p4d_core import Choice


def test_corrupt_or_unpinned_bytes_rejected(tmp_path: Path) -> None:
    p = tmp_path / "unusable.txt"
    p.write_bytes(b"broken")
    with pytest.raises(ValueError):
        verify_bytes(p, "0" * 64)
    s = hashlib.sha256(p.read_bytes()).hexdigest()
    assert verify_bytes(p, s) == b"broken"
    with pytest.raises(ValueError):
        verify_bytes(Path(__file__), s)
    with pytest.raises(ValueError):
        decode_public(b"[]")
    with pytest.raises(ValueError):
        decode_public(b'[{"id":"x","id":"y"}]')


def test_blind_scoring_rejects_substituted_choice() -> None:
    t = probes()[0]
    wrong = Choice((("delete", "map"),))
    with pytest.raises(ValueError):
        seal_score(t, "fake")
    assert not seal_score(t, wrong.id)["success"]


def test_reject_public_probe_as_independent() -> None:
    import json

    v = probes()[0].view
    with pytest.raises(ValueError, match="overlap"):
        decode_public(json.dumps([dict(id="example", goal=v.goal, names=v.names)]).encode())
