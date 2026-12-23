"""Week 2 planning only. Exact one-sided McNemar under independent paired tasks."""

import json
import math
from functools import cache
from typing import Any


@cache
def critical(d: int) -> int:
    """Smallest worsening count with upper Bin(d, 1/2) tail <= 1/20."""
    tail = 0
    for k in range(d, -1, -1):
        tail += math.comb(d, k)
        if 20 * tail > 2**d:
            return k + 1
    raise AssertionError("empty distribution")


@cache
def rejection(d: int, worsen: float) -> float:
    # Conditional on discordant count. Include ties as non-rejections.
    return math.fsum(
        math.comb(d, k) * worsen**k * (1 - worsen) ** (d - k) for k in range(critical(d), d + 1)
    )


def power(n: int, delta: float, reverse: float, baseline: float) -> float:
    """Average conditional rejection probability over discordant counts."""
    if not (0 <= reverse <= baseline <= 1 - delta - reverse and delta >= 0 and 0 <= n <= 500):
        raise ValueError("infeasible pair probabilities or sample size")
    discordance = delta + 2 * reverse
    if not discordance:
        return 0.0
    worsen = (delta + reverse) / discordance
    return math.fsum(
        math.comb(n, d) * discordance**d * (1 - discordance) ** (n - d) * rejection(d, worsen)
        for d in range(5, n + 1)
    )


def independent_n(delta: float, reverse: float, baseline: float) -> int | None:
    # Do not assume monotonicity for a discrete test.
    return next((n for n in range(5, 501) if power(n, delta, reverse, baseline) >= 0.8), None)


def wilson(count: int, n: int) -> tuple[float, float]:
    """Descriptive independent-task 95% interval. Do not use for family inference."""
    if not 0 <= count <= n or not n:
        raise ValueError("empty or invalid denominator")
    z = 1.95996398454
    center = (count + z**2 / 2) / (n + z**2)
    half = z * math.sqrt(count * (1 - count / n) + z**2 / 4) / (n + z**2)
    return max(0.0, center - half), min(1.0, center + half)


def plan(baseline: float, reverse: float, rho: float, m: int = 5) -> dict[str, Any]:
    if not 0 <= rho <= 1 or m < 1:
        raise ValueError("invalid cluster assumptions")
    effect = 1 + (m - 1) * rho
    effective = math.floor(400 / effect)
    independent = independent_n(0.10, reverse, baseline)
    detectable = next(
        (
            p
            for p in range(1, 101)
            if baseline + p / 100 + reverse <= 1
            and power(effective, p / 100, reverse, baseline) >= 0.8
        ),
        None,
    )
    return dict(
        baseline=baseline,
        reverse=reverse,
        rho=rho,
        family_size=m,
        approval_n_10pp=math.ceil(independent * effect) if independent else None,
        mde_pp_grid_400=detectable,
        effective_n_400=effective,
        false_reject_null_400=power(effective, 0, reverse, baseline),
        power_10pp_400=power(effective, 0.10, reverse, baseline),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            [
                plan(b, c, r)
                for b, c in ((0.02, 0.02), (0.10, 0.05), (0.30, 0.10))
                for r in (0, 0.1, 0.3)
            ],
            indent=2,
        )
    )
