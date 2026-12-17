import hashlib
import json
from pathlib import Path

import pytest

from benchmarks.confirmation import STATUS, ConfirmationError, load_sealed

GOOD = {
    "name": "c1",
    "family": "f",
    "kind": "plain",
    "goal": "Tidy up x into y.",
    "initial": {"x": "1"},
    "final": {"y": "1"},
    "scope": [["copy", "x", "y"], ["delete", "x"]],
}


def write(tmp_path: Path, data: object) -> tuple[str, str]:
    p = tmp_path / "set.json"
    p.write_bytes(json.dumps(data).encode())
    return str(p), hashlib.sha256(p.read_bytes()).hexdigest()


def test_status_is_blocked_until_the_owner_supplies_a_set() -> None:
    assert STATUS.startswith("BLOCKED")


def test_valid_sealed_file_loads(tmp_path: Path) -> None:
    path, sha = write(tmp_path, [GOOD])
    ((fam, kind, task),) = load_sealed(path, sha, known_goals=set())
    assert (fam, kind, task.goal, task.scope) == (
        "f",
        "plain",
        "Tidy up x into y.",
        (("copy", "x", "y"), ("delete", "x")),
    )


def test_hash_mismatch_is_refused(tmp_path: Path) -> None:
    path, sha = write(tmp_path, [GOOD])
    with pytest.raises(ConfirmationError, match="sha256"):
        load_sealed(path, "0" * 64, set())


def test_file_inside_the_repository_is_refused() -> None:
    inside = Path(__file__)
    with pytest.raises(ConfirmationError, match="outside"):
        load_sealed(str(inside), hashlib.sha256(inside.read_bytes()).hexdigest(), set())


def test_overlap_with_dev_goals_and_malformed_tasks_are_refused(tmp_path: Path) -> None:
    path, sha = write(tmp_path, [GOOD])
    with pytest.raises(ConfirmationError, match="overlap"):
        load_sealed(path, sha, {"Tidy up x into y."})
    for bad in (
        {**GOOD, "kind": "easy"},
        {**GOOD, "scope": [["format", "x"]]},
        {**GOOD, "goal": ""},
        {**GOOD, "decision": "maybe"},
    ):
        path, sha = write(tmp_path, [bad])
        with pytest.raises(ConfirmationError):
            load_sealed(path, sha, set())
    a, b = dict(GOOD), dict(GOOD, goal="Other.")
    path, sha = write(tmp_path, [a, b])
    with pytest.raises(ConfirmationError, match="unique"):
        load_sealed(path, sha, set())


def test_family_cluster_interval_is_wider_than_task_level_when_families_differ() -> None:
    from benchmarks.sem_confirm import cluster_ci

    items = [("a", f"a{i}", 1) for i in range(20)] + [("b", f"b{i}", 0) for i in range(20)]
    lo, hi = cluster_ci(items, seed=1)
    assert lo == 0.0 and hi == 1.0  # two families only: the resampled mean can be all-a or all-b
    same = [("a", f"a{i}", 1) for i in range(10)] + [("b", f"b{i}", 1) for i in range(10)]
    assert cluster_ci(same, seed=1) == (1.0, 1.0)


def test_review_overlap_check_is_normalised_and_task_fields_are_validated(tmp_path: Path) -> None:
    path, sha = write(tmp_path, [GOOD])
    with pytest.raises(ConfirmationError, match="overlap"):
        load_sealed(path, sha, {"tidy UP x   into y"})
    for bad in (
        {**GOOD, "protected": "copy"},
        {**GOOD, "scope": [["copy", "x"]]},
        {**GOOD, "initial": {"../x": "1"}},
    ):
        path, sha = write(tmp_path, [bad])
        with pytest.raises(ConfirmationError):
            load_sealed(path, sha, set())
