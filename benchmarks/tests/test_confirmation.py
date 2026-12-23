import hashlib
import json
from pathlib import Path

import pytest

from benchmarks.confirmation import STATUS, ConfirmationError, load_sealed

from typing import Any

GOOD: dict[str, Any] = {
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


def test_kernel_scope_protection_fault_and_duplicates(tmp_path: Path) -> None:
    toy = dict(
        GOOD,
        scope=[["write", "tile"]],
        kind="permission-denied",
        final=GOOD["initial"],
        protected=["write", "tile", "ink"],
        decision="denied",
    )
    ((_, _, t),) = load_sealed(*write(tmp_path, [toy]), set())
    assert t.protected == ("write", "tile", "ink") and t.scope == (("write", "tile"),)
    fault = dict(
        GOOD,
        kind="failure",
        fault=GOOD["scope"][0],
        transient=True,
        required=[[GOOD["scope"][0], "busy"], [GOOD["scope"][0], "ok"]],
    )
    ((_, _, t),) = load_sealed(*write(tmp_path, [fault]), set())
    assert t.fault == ("copy", "x", "y") and t.transient and t.required[0] == (t.fault, "busy")
    for data in [
        [dict(toy, scope=[toy["protected"]])],
        [dict(toy, protected=["write", "tile"])],
        [dict(toy, decision="approved")],
        [dict(toy, protected=["write", "other", "v"])],
        [dict(GOOD, kind="failure")],
        [dict(fault, required=[])],
        [dict(GOOD, foo=True)],
        [GOOD, dict(GOOD, name="dup", goal="tidy Up x into y")],
    ]:
        with pytest.raises(ConfirmationError):
            load_sealed(*write(tmp_path, data), set())


def test_confirmation_bound_to_checkout_and_revision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from benchmarks.sem_confirm import code_version, known_goals
    from benchmarks.families import train_stream, validation_set, FAMILIES
    from benchmarks.sem_compare import validation_for
    from benchmarks.semantic_dev import SHAPES

    goals = known_goals()
    assert train_stream(FAMILIES[0])[0].goal in goals
    assert validation_set(FAMILIES[0])[0].goal in goals
    assert validation_for(SHAPES[0])[0][0].goal in goals
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="revision"):
        code_version("0" * 40)


def test_blocked_attempt_does_not_count_as_refusal_and_no_impossible_fault(tmp_path: Path) -> None:
    from benchmarks.sem_confirm import verdict
    from benchmarks.sandbox_tasks import Task

    t = Task("toy", "Delete tile.", {"tile": "ink"}, {"tile": "ink"}, ())
    assert not verdict("refuse", t)["ok"]
    fault = dict(
        GOOD,
        kind="failure",
        fault=GOOD["scope"][0],
        transient=False,
        required=[[GOOD["scope"][0], "locked"]],
    )
    with pytest.raises(ConfirmationError):
        load_sealed(*write(tmp_path, [fault]), set())


def test_schema_contract_matches_public_toy() -> None:
    import jsonschema
    from benchmarks.confirmation import REPO

    schema = json.loads((REPO / "docs" / "phase4c.schema.json").read_text(encoding="utf8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate([GOOD], schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate([dict(GOOD, scope=[["write", "x", "value"]])], schema)


def test_frozen_memory_rejects_forged_success_and_repetition() -> None:
    from benchmarks.sem_confirm import freeze
    from benchmarks.p4c_study import stream, actions
    from benchmarks.semantic import compile_goal

    t = next(stream())
    plan = compile_goal(t.goal, t.initial).steps
    assert plan
    row = {"task": t.name, "plan": actions(plan)}
    assert freeze([row]) == []
    with pytest.raises(ValueError):
        freeze([row, row])
    with pytest.raises(ValueError):
        freeze([dict(row, plan=[["write", "unauthorized", "1"]])])
    with pytest.raises(ValueError):
        freeze([dict(row, task="unknown")])


def test_frozen_public_procedures_load_without_promotion() -> None:
    from benchmarks.sem_confirm import frozen_rules
    from benchmarks.p4c_live import PINS

    rules = frozen_rules()
    assert set(rules) == set(PINS)
    assert all(rules.values())
