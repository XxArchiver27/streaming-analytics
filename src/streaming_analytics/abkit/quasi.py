"""Quasi-experiments: difference-in-differences."""

from __future__ import annotations

import pandas as pd
import statsmodels.formula.api as smf

from streaming_analytics.abkit.tests import TestResult


def did(df: pd.DataFrame, outcome: str, treated_col: str, post_col: str,
        cluster_col: str | None = None, controls: list[str] | None = None,
        absorb_main: bool = False, alpha: float = 0.05) -> TestResult:
    """OLS DiD: outcome ~ treated + post + treated:post (+ controls); effect = interaction.

    absorb_main=True drops the treated/post main effects — use it when `controls` contain
    unit and time fixed effects (two-way FE), which already absorb them.
    """
    if df.empty:
        raise ValueError("empty frame")
    d = df.copy()
    d["_treated"] = d[treated_col].astype(int)
    d["_post"] = d[post_col].astype(int)
    rhs = ("_treated:_post" if absorb_main else "_treated * _post") + "".join(f" + {c}" for c in (controls or []))
    model = smf.ols(f"{outcome} ~ {rhs}", data=d)
    if cluster_col:
        res = model.fit(cov_type="cluster", cov_kwds={"groups": d[cluster_col]})
    else:
        res = model.fit(cov_type="HC1")
    term = "_treated:_post"
    lo, hi = res.conf_int(alpha).loc[term]
    return TestResult(float(res.params[term]), float(lo), float(hi), float(res.pvalues[term]))
