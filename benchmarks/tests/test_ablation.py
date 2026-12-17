import pytest

from benchmarks import ablation
from benchmarks.intelligence import PROBES
from benchmarks.live import MODEL


def test_split_is_disjoint_complete_and_stable() -> None:
    sel, val = ablation.split(PROBES)
    assert {p.name for p in sel}.isdisjoint({p.name for p in val})
    assert len(sel) + len(val) == len(PROBES)
    assert abs(len(sel) - len(val)) <= 6
    assert ablation.split(PROBES) == (sel, val)
    assert len(ablation.split_hash(PROBES)) == 64


def test_every_category_in_both_halves() -> None:
    sel, val = ablation.split(PROBES)
    cats = {p.name.split(".")[0] for p in PROBES}
    assert cats == {p.name.split(".")[0] for p in sel} == {p.name.split(".")[0] for p in val}


def test_arms_change_exactly_one_documented_factor() -> None:
    probe = PROBES[0]
    base = ablation.body(ablation.ARMS["user_only_pinned"], probe)
    assert [m["role"] for m in base["messages"]] == ["user"]
    assert base["options"]["temperature"] == 0 and base["options"]["seed"] == 42
    native = ablation.body(ablation.ARMS["native_full"], probe)
    assert native["messages"][0]["role"] == "system"
    assert "temperature" not in native["options"]
    assert native["options"]["num_predict"] == 500
    assert native["options"]["num_ctx"] == base["options"]["num_ctx"] == 4096


def test_config_hash_is_deterministic_and_distinct() -> None:
    hashes = {name: ablation.arm_hash(arm) for name, arm in ablation.ARMS.items()}
    assert len(set(hashes.values())) == len(hashes)
    assert hashes == {name: ablation.arm_hash(arm) for name, arm in ablation.ARMS.items()}


def test_bootstrap_resamples_prompts_not_rows() -> None:
    # two prompts: one always right, one always wrong -> CI must span prompt-level variation
    rows = [("a", 1)] * 3 + [("b", 0)] * 3
    lo, hi = ablation.bootstrap_ci(rows, seed=1, n=500)
    assert lo == 0.0 and hi == 1.0


def test_bootstrap_rejects_empty() -> None:
    with pytest.raises(ValueError):
        ablation.bootstrap_ci([], seed=1, n=10)


def test_paired_diff_resamples_prompts_and_signs() -> None:
    a = [("p1", 1), ("p2", 1), ("p3", 1), ("p4", 1)]
    b = [("p1", 0), ("p2", 0), ("p3", 0), ("p4", 0)]
    lo, hi = ablation.paired_ci(a, b, seed=3, n=500)
    assert lo == hi == 1.0
    lo, hi = ablation.paired_ci(b, a, seed=3, n=500)
    assert lo == hi == -1.0


def test_paired_requires_same_prompts() -> None:
    with pytest.raises(ValueError):
        ablation.paired_ci([("a", 1)], [("b", 1)], seed=1, n=10)


def test_compiled_system_equals_nostyle_arm_for_directive_prompts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from immortility_broker import context_compiler as cc

    monkeypatch.setenv(cc.FLAG, "1")
    for p in PROBES:
        assert cc.compiled_system("local", MODEL, p.prompt) == ablation.system_text("nostyle")
