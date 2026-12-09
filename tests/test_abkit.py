import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

from streaming_analytics.abkit import (
    bootstrap_diff,
    cuped,
    delta_method_ratio,
    did,
    holm,
    mde_proportion,
    sample_size_proportion,
    srm_check,
    welch_ttest,
    ztest_proportions,
)


def test_sample_size_matches_statsmodels():
    n = sample_size_proportion(0.10, 0.01)
    es = proportion_effectsize(0.11, 0.10)
    ref = NormalIndPower().solve_power(effect_size=es, alpha=0.05, power=0.8, ratio=1.0)
    assert abs(n - ref) / ref < 0.02
    assert 14000 < n < 15500


def test_mde_inverts_sample_size():
    n = sample_size_proportion(0.20, 0.02)
    assert mde_proportion(0.20, n) == pytest.approx(0.02, abs=0.001)


def test_srm():
    assert srm_check(5000, 5200).is_srm is False
    assert srm_check(5000, 5600).is_srm is True


def test_ztest_detects_effect():
    r = ztest_proportions(1000, 10000, 1150, 10000)
    assert r.effect == pytest.approx(0.015)
    assert r.p_value < 0.01 and r.ci_low > 0


def test_cuped_reduces_variance():
    rng = np.random.default_rng(1)
    x = rng.normal(size=20000)
    y = 0.7 * x + np.sqrt(1 - 0.49) * rng.normal(size=20000)
    adj = cuped(y, x)
    assert np.var(adj) / np.var(y) == pytest.approx(0.51, abs=0.03)
    assert np.mean(adj) == pytest.approx(np.mean(y))


def test_cuped_constant_covariate_raises():
    with pytest.raises(ValueError):
        cuped(np.arange(10.0), np.ones(10))


def test_bootstrap_close_to_welch():
    rng = np.random.default_rng(2)
    a, b = rng.exponential(100, 4000), rng.exponential(110, 4000)
    bt, wt = bootstrap_diff(a, b, n_boot=4000), welch_ttest(a, b)
    assert bt.effect == pytest.approx(wt.effect)
    assert bt.ci_low == pytest.approx(wt.ci_low, rel=0.15)
    assert bt.ci_high == pytest.approx(wt.ci_high, rel=0.15)


def test_empty_input_raises():
    with pytest.raises(ValueError):
        welch_ttest(np.array([]), np.array([1.0, 2.0]))


def test_delta_method_ratio():
    rng = np.random.default_rng(3)
    den_c = rng.poisson(5, 5000) + 1
    den_t = rng.poisson(5, 5000) + 1
    num_c = rng.binomial(den_c, 0.30)
    num_t = rng.binomial(den_t, 0.33)
    r = delta_method_ratio(num_c, den_c, num_t, den_t)
    assert r.effect == pytest.approx(0.03, abs=0.01)
    assert r.p_value < 0.001


def test_holm():
    adj = holm([0.01, 0.04, 0.03])
    assert adj == pytest.approx([0.03, 0.06, 0.06])


def test_did_recovers_effect():
    rng = np.random.default_rng(4)
    rows = []
    for unit in range(40):
        treated = unit < 20
        for t in range(20):
            post = t >= 10
            y = 5 + 0.3 * t + (1.0 if treated else 0) + (2.0 if treated and post else 0)
            rows.append((unit, t, treated, post, y + rng.normal(0, 0.5)))
    df = pd.DataFrame(rows, columns=["unit", "t", "treated", "post", "y"])
    r = did(df, "y", "treated", "post", cluster_col="unit")
    assert r.effect == pytest.approx(2.0, abs=0.2)
    assert r.p_value < 0.001


def test_delta_method_constant_ratio_raises():
    ones = np.ones(100)
    with pytest.raises(ValueError):
        delta_method_ratio(ones, ones, ones, ones)


def test_did_two_way_fixed_effects():
    rng = np.random.default_rng(5)
    rows = []
    for unit in range(30):
        treated = unit < 15
        for t in range(16):
            post = t >= 8
            y = unit * 0.2 + np.sin(t) + (1.5 if treated and post else 0) + rng.normal(0, 0.3)
            rows.append((unit, t, treated, post, y))
    df = pd.DataFrame(rows, columns=["unit", "t", "treated", "post", "y"])
    r = did(df, "y", "treated", "post", cluster_col="unit",
            controls=["C(unit)", "C(t)"], absorb_main=True)
    assert r.effect == pytest.approx(1.5, abs=0.15)
    assert r.ci_high - r.ci_low < 0.5
