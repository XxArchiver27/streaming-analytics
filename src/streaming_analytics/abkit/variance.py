"""Variance reduction."""

from __future__ import annotations

import numpy as np


def cuped(y, x) -> np.ndarray:
    """CUPED: y − θ(x − mean(x)), θ = cov(y, x) / var(x). Use a pre-experiment covariate x."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    if y.size == 0 or y.size != x.size:
        raise ValueError("y and x must be non-empty and of equal length")
    vx = x.var(ddof=1)
    if vx == 0:
        raise ValueError("covariate has zero variance")
    theta = np.cov(y, x, ddof=1)[0, 1] / vx
    return y - theta * (x - x.mean())
