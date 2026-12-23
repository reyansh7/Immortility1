"""The report runtime check: portable, and closed to changed, added and linked files."""

import _winapi
import hashlib
import json
import py_compile
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

from immortility_broker import artifacts
from immortility_broker.config import ROOT
from immortility_broker.contracts import BrokerError
from test_reports import report_draft, report_sources

__all__ = ["report_draft", "report_sources"]  # fixtures shared with the report tests

MANIFEST = "config/artifact-runtime.json"
PYTHON = ".venv-artifacts/Scripts/python.exe"
SETTINGS = ".venv-artifacts/pyvenv.cfg"
WORKER = "integrations/artifacts/report_worker.py"
SITE = ".venv-artifacts/Lib/site-packages"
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


def settings_text(home=sys.base_prefix):
    return f"home = {home}\r\nimplementation = CPython\r\ninclude-system-site-packages = false\r\n"


def small_runtime(root):
    root.mkdir(parents=True, exist_ok=True)
    for name in (*LISTED, PYTHON):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    (root / SETTINGS).write_bytes(settings_text().encode())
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


def copy_reviewed_runtime(root):
    """Copy exactly what the check needs from the installed report runtime."""
    listed = json.loads((ROOT / MANIFEST).read_text())["files"]
    for name in (*listed, PYTHON, SETTINGS, MANIFEST):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    return root


@pytest.fixture
def moved_runtime(tmp_path, monkeypatch):
    root = copy_reviewed_runtime(tmp_path / "moved runtime")
    monkeypatch.setattr(artifacts, "ROOT", root)
    return root


@pytest.mark.parametrize("name", [*LISTED, PYTHON, SETTINGS, MANIFEST])
@pytest.mark.parametrize("damage", ["changed", "removed"])
def test_a_changed_or_removed_file_is_rejected(tmp_path, monkeypatch, name, damage):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path))
    artifacts.reviewed_runtime()
    if damage == "removed":
        (tmp_path / name).unlink()
    else:
        (tmp_path / name).write_bytes((tmp_path / name).read_bytes() + b"tampered")
    assert_rejected()


@pytest.mark.parametrize(
    "name",
    [
        f"{SITE}/planted.pth",
        f"{SITE}/sitecustomize.py",
        f"{SITE}/library/__init__.py",  # a package that would shadow library.py
        f"{SITE}/planted.pyc",
        f"{SITE}/__pycache__/planted.py",
        ".venv-artifacts/Scripts/planted.dll",
        ".venv-artifacts/planted.txt",
    ],
)
def test_an_unreviewed_file_is_rejected(tmp_path, monkeypatch, name):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path))
    artifacts.reviewed_runtime()
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_bytes(b"unreviewed")
    assert_rejected()


def test_cached_bytecode_left_by_normal_use_is_accepted(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path))
    cache = tmp_path / SITE / "__pycache__"
    cache.mkdir()
    (cache / "library.cpython-313.pyc").write_bytes(b"cache")
    artifacts.reviewed_runtime()


def test_a_linked_folder_inside_the_runtime_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path / "root"))
    (tmp_path / "outside").mkdir()
    _winapi.CreateJunction(str(tmp_path / "outside"), str(tmp_path / "root" / SITE / "linked"))
    assert_rejected()


@pytest.mark.parametrize(
    "text",
    [
        settings_text(home="C:\\somewhere else"),
        settings_text().replace("packages = false", "packages = true"),
        settings_text() + "home = C:\\somewhere else\r\n",
        settings_text() + "executable = C:\\somewhere else\\python.exe\r\n",
        settings_text() + "home=C:\\somewhere else\r\n",
        settings_text().split("\r\n", 1)[1],
        "",
        # The launcher finds "home =" anywhere in the file, not only at the start of a line.
        "uv = home = C:\\somewhere else\r\n" + settings_text(),
        settings_text().replace("CPython", "home = C:\\somewhere else"),
    ],
    ids=[
        "home",
        "system-packages",
        "second-home",
        "unknown-key",
        "loose-line",
        "no-home",
        "empty",
        "home-inside-uv",
        "home-inside-implementation",
    ],
)
def test_altered_interpreter_settings_are_rejected(tmp_path, monkeypatch, text):
    monkeypatch.setattr(artifacts, "ROOT", small_runtime(tmp_path))
    (tmp_path / SETTINGS).write_bytes(text.encode())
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
    copy_reviewed_runtime(tmp_path)
    monkeypatch.setattr(artifacts, "ROOT", tmp_path)
    artifacts.reviewed_runtime()
    for name in (*LAUNCHERS, *LAUNCHER_RECORDS):
        original = (tmp_path / name).read_bytes()
        (tmp_path / name).write_bytes(original.replace(b"python.exe", b"qython.exe") + b" ")
        assert_rejected()
        (tmp_path / name).write_bytes(original)
    artifacts.reviewed_runtime()


def leaves_a_mark(marker):
    return f"import pathlib; pathlib.Path({str(marker)!r}).write_text('ran')\n"


async def build_report(tmp_path, draft, sources):
    (tmp_path / "data").mkdir()
    return await artifacts.Artifacts(tmp_path / "data").create(str(uuid4()), draft, sources)


async def test_a_planted_pth_file_stops_the_report_before_anything_runs(
    moved_runtime, tmp_path, report_draft, report_sources
):
    marker = tmp_path / "marker"
    # A .pth line that starts with "import" runs when Python starts.
    (moved_runtime / SITE / "planted.pth").write_text(leaves_a_mark(marker))
    with pytest.raises(BrokerError) as refused:
        await build_report(tmp_path, report_draft, report_sources)
    assert refused.value.code == "artifact_unavailable"
    assert not marker.exists()


async def test_the_worker_runs_no_startup_file_even_if_the_check_is_skipped(
    moved_runtime, tmp_path, monkeypatch, report_draft, report_sources
):
    marker = tmp_path / "marker"
    (moved_runtime / SITE / "planted.pth").write_text(leaves_a_mark(marker))
    (moved_runtime / SITE / "sitecustomize.py").write_text(leaves_a_mark(marker))
    runtime = (moved_runtime / PYTHON, moved_runtime / WORKER)
    monkeypatch.setattr(artifacts, "reviewed_runtime", lambda: runtime)
    result = await build_report(tmp_path, report_draft, report_sources)
    assert {ref["artifact_id"] for ref in result["artifacts"]} == {"report.md", "report.pdf"}
    assert not marker.exists()


async def test_poisoned_cached_bytecode_is_not_loaded_by_the_worker(
    moved_runtime, tmp_path, report_draft, report_sources
):
    marker = tmp_path / "marker"
    (tmp_path / "poison.py").write_text(leaves_a_mark(marker))
    py_compile.compile(
        str(tmp_path / "poison.py"),
        cfile=str(moved_runtime / SITE / "docx/__pycache__/__init__.cpython-313.pyc"),
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
        doraise=True,
    )
    # Control: Python started without the worker's cache prefix does load it.
    subprocess.run([str(moved_runtime / PYTHON), "-I", "-c", "import docx"], capture_output=True)
    assert marker.exists()
    marker.unlink()
    await build_report(tmp_path, report_draft, report_sources)
    assert not marker.exists()
