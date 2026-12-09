"""Experiment design: sample size, MDE, sample ratio mismatch."""

from __future__ import annotations

import math
from dataclasses import dataclass

from scipy import stats


def _z(alpha: float, power: float) -> float:
    return stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)


def sample_size_proportion(p_base: float, mde_abs: float, alpha: float = 0.05,
                           power: float = 0.8, ratio: float = 1.0) -> int:
    """Users per control group to detect an absolute lift `mde_abs` (Cohen's h, two-sided)."""
    if not 0 < p_base < 1 or not 0 < p_base + mde_abs < 1 or mde_abs == 0:
        raise ValueError("p_base and p_base + mde_abs must be in (0, 1), mde_abs != 0")
    h = abs(2 * math.asin(math.sqrt(p_base + mde_abs)) - 2 * math.asin(math.sqrt(p_base)))
    n = (_z(alpha, power) / h) ** 2 * (1 + 1 / ratio)
    return math.ceil(n)


def mde_proportion(p_base: float, n_per_group: int, alpha: float = 0.05,
                   power: float = 0.8) -> float:
    """Smallest absolute lift detectable with `n_per_group` users in each of two groups."""
    if n_per_group <= 0:
        raise ValueError("n_per_group must be positive")
    h = _z(alpha, power) * math.sqrt(2 / n_per_group)
    p2 = math.sin((2 * math.asin(math.sqrt(p_base)) + h) / 2) ** 2
    return p2 - p_base


@dataclass(frozen=True)
class SRMResult:
    chi2: float
    p_value: float
    is_srm: bool


def srm_check(n_control: int, n_treatment: int, expected_ratio: float = 0.5,
              threshold: float = 0.001) -> SRMResult:
    """Chi-square goodness-of-fit for the split; p < threshold means the split is broken."""
    total = n_control + n_treatment
    if total == 0:
        raise ValueError("empty groups")
    exp = [total * (1 - expected_ratio), total * expected_ratio]
    chi2, p = stats.chisquare([n_control, n_treatment], exp)
    return SRMResult(float(chi2), float(p), bool(p < threshold))
