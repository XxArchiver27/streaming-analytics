"""Hypothesis tests returning a uniform TestResult (effect = treatment − control)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class TestResult:
    __test__ = False  # not a pytest test class
    effect: float
    ci_low: float
    ci_high: float
    p_value: float


def _arr(x, name: str) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if a.size == 0:
        raise ValueError(f"{name} is empty")
    return a


def ztest_proportions(x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = 0.05) -> TestResult:
    if min(n_c, n_t) <= 0:
        raise ValueError("group sizes must be positive")
    p_c, p_t = x_c / n_c, x_t / n_t
    p_pool = (x_c + x_t) / (n_c + n_t)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se_pool if se_pool > 0 else 0.0
    se = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    q = stats.norm.ppf(1 - alpha / 2)
    d = p_t - p_c
    return TestResult(d, d - q * se, d + q * se, float(2 * stats.norm.sf(abs(z))))


def welch_ttest(control, treatment, alpha: float = 0.05) -> TestResult:
    a, b = _arr(control, "control"), _arr(treatment, "treatment")
    va, vb = a.var(ddof=1) / a.size, b.var(ddof=1) / b.size
    se = np.sqrt(va + vb)
    if se == 0:
        raise ValueError("zero variance in both groups")
    d = b.mean() - a.mean()
    df = (va + vb) ** 2 / (va**2 / (a.size - 1) + vb**2 / (b.size - 1))
    q = stats.t.ppf(1 - alpha / 2, df)
    p = 2 * stats.t.sf(abs(d / se), df)
    return TestResult(float(d), float(d - q * se), float(d + q * se), float(p))


def bootstrap_diff(control, treatment, stat=np.mean, n_boot: int = 10_000, seed: int = 0,
                   alpha: float = 0.05) -> TestResult:
    """Percentile bootstrap CI for stat(treatment) − stat(control); two-sided p from the CI."""
    a, b = _arr(control, "control"), _arr(treatment, "treatment")
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        diffs[i] = stat(rng.choice(b, b.size)) - stat(rng.choice(a, a.size))
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    p = 2 * min((diffs <= 0).mean(), (diffs >= 0).mean())
    return TestResult(float(stat(b) - stat(a)), float(lo), float(hi), float(min(p, 1.0)))


def _ratio_var(num: np.ndarray, den: np.ndarray) -> tuple[float, float]:
    n = num.size
    r = num.sum() / den.sum()
    md = den.mean()
    cov = np.cov(num, den, ddof=1)
    var = (cov[0, 0] - 2 * r * cov[0, 1] + r**2 * cov[1, 1]) / (n * md**2)
    return float(r), float(var)


def delta_method_ratio(num_c, den_c, num_t, den_t, alpha: float = 0.05) -> TestResult:
    """Ratio metric (e.g. plays per session) with user-level randomisation, via delta method."""
    nc, dc = _arr(num_c, "num_c"), _arr(den_c, "den_c")
    nt, dt = _arr(num_t, "num_t"), _arr(den_t, "den_t")
    rc, vc = _ratio_var(nc, dc)
    rt, vt = _ratio_var(nt, dt)
    se = np.sqrt(vc + vt)
    if not se > 0:
        raise ValueError("zero variance of the ratio metric in both groups")
    d = rt - rc
    q = stats.norm.ppf(1 - alpha / 2)
    return TestResult(d, d - q * se, d + q * se, float(2 * stats.norm.sf(abs(d / se))))


def holm(p_values: list[float]) -> list[float]:
    """Holm–Bonferroni adjusted p-values (same order as input)."""
    p = np.asarray(p_values, float)
    m = p.size
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * p[idx])
        adj[idx] = min(running, 1.0)
    return adj.tolist()
