"""The report runtime check: portable across folders, and closed to changed files.

It reads only the files the manifest lists. A file added to the runtime is not noticed.
"""

import hashlib
import json
import shutil

import pytest

from immortility_broker import artifacts
from immortility_broker.config import ROOT
from immortility_broker.contracts import BrokerError

MANIFEST = "config/artifact-runtime.json"
PYTHON = ".venv-artifacts/Scripts/python.exe"
LAUNCHERS = (
    ".venv-artifacts/Scripts/normalizer.exe",
    ".venv-artifacts/Scripts/pypdfium2.exe",
)
LAUNCHER_RECORDS = (
    ".venv-artifacts/Lib/site-packages/charset_normalizer-3.5.2.dist-info/RECORD",
    ".venv-artifacts/Lib/site-packages/pypdfium2-5.13.0.dist-info/RECORD",
)
LISTED = (
    ".venv-artifacts/Scripts/tool.exe",
    ".venv-artifacts/Lib/site-packages/library.py",
    "integrations/artifacts/report_worker.py",
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def small_runtime(root):
    root.mkdir(parents=True, exist_ok=True)
    for name in (*LISTED, PYTHON):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    (root / "config").mkdir()
    (root / MANIFEST).write_text(
        json.dumps(
            {
                "python_sha256": sha256(root / PYTHON),
                "files": {name: sha256(root / name) for name in LISTED},
            }
        )
    )
    return root


def assert_rejected():
    with pytest.raises(BrokerError) as refused:
        artifacts.reviewed_runtime()
    assert refused.value.code == "artifact_unavailable"


def test_the_same_runtime_is_accepted_from_any_folder(tmp_path, monkeypatch):
    for folder in ("first", "a much longer folder name/second"):
        root = small_runtime(tmp_path / folder)
        monkeypatch.setattr(artifacts, "ROOT", root)
        assert artifacts.reviewed_runtime() == (root / PYTHON, root / LISTED[2])


@pytest.mark.parametrize("name", [*LISTED, PYTHON, MANIFEST])
@pytest.mark.parametrize("damage", ["changed", "removed"])
def test_a_changed_or_removed_file_is_rejected(tmp_path, monkeypatch, name, damage):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path))
    artifacts.reviewed_runtime()
    if damage == "removed":
        (tmp_path / name).unlink()
    else:
        (tmp_path / name).write_bytes((tmp_path / name).read_bytes() + b"tampered")
    assert_rejected()


def test_the_path_dependent_files_stay_listed():
    listed = json.loads((ROOT / MANIFEST).read_text())["files"]
    assert set(LAUNCHERS) | set(LAUNCHER_RECORDS) <= set(listed)


# The two tests below need the real report runtime; see CONTRIBUTING.md.


def test_reviewed_launchers_name_no_folder():
    """A launcher that embeds its install folder can only match one machine."""
    listed = json.loads((ROOT / MANIFEST).read_text())["files"]
    for name in LAUNCHERS:
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == listed[name], name
        assert b"#!python.exe" in data, name
        assert str(ROOT).encode() not in data, name


def test_reviewed_runtime_moves_folder_and_still_detects_tampering(tmp_path, monkeypatch):
    listed = json.loads((ROOT / MANIFEST).read_text())["files"]
    for name in (*listed, PYTHON, MANIFEST):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, tmp_path / name)
    monkeypatch.setattr(artifacts, "ROOT", tmp_path)
    artifacts.reviewed_runtime()
    for name in (*LAUNCHERS, *LAUNCHER_RECORDS):
        original = (tmp_path / name).read_bytes()
        (tmp_path / name).write_bytes(original.replace(b"python.exe", b"qython.exe") + b" ")
        assert_rejected()
        (tmp_path / name).write_bytes(original)
    artifacts.reviewed_runtime()
