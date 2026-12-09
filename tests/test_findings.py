"""Do the notebooks rediscover the effects injected into the simulation?

Notebooks never read generator/effects.yaml; this test is the only place where findings are
compared with the ground truth. Run after `make notebooks` (skipped when findings are absent).
"""

import json

import pytest
import yaml

from streaming_analytics.config import project_path

FINDINGS = project_path("reports/findings.json")
pytestmark = pytest.mark.skipif(not FINDINGS.exists(), reason="run the notebooks first")


@pytest.fixture(scope="module")
def f():
    return json.loads(FINDINGS.read_text())


@pytest.fixture(scope="module")
def truth():
    return yaml.safe_load(project_path("generator/effects.yaml").read_text())


def test_experiment_effect_recovered(f, truth):
    e = f["experiment"]
    true_uplift = truth["onboarding_experiment"]["trial_uplift_abs"]
    assert not e["srm"]
    assert e["trial_p"] < 0.05
    assert e["trial_ci"][0] <= true_uplift <= e["trial_ci"][1]


def test_price_increase_regions_and_effect(f, truth):
    p, t = f["price_increase"], truth["price_increase"]
    assert sorted(p["treated_regions"]) == sorted(t["regions"])
    assert p["change_month"] == t["date"]
    assert p["price_change"] == pytest.approx(t["price_multiplier"] - 1, abs=0.02)
    assert p["churn_did_p"] < 0.05 and p["churn_did"] > 0
    assert p["pretrends_ok"]
    # the hazard multiplier maps to a relative churn increase of the same order
    assert 0.15 < p["churn_relative"] < 0.6


def test_bad_channel_found(f, truth):
    bad = truth["bad_channel"]["channel"]
    assert f["retention"]["worst_channel"] == bad
    assert f["retention"]["churn_or_p_value"][bad] < 0.001
    assert f["unit_economics"]["worst_channel"] == bad


def test_non_english_viewers_churn_less(f):
    c = f["content"]
    assert c["kadr_non_en_or_per_25pp"] < 1 and c["kadr_non_en_p"] < 0.05


def test_data_incidents_detected(f, truth):
    dq, inc, bug = f["data_quality"], truth["data_incidents"], truth["release_bug"]
    assert inc["duplicate_events_date"] in dq["duplicate_dates"]
    assert {"date": inc["missing_platform_date"], "platform": inc["missing_platform"]} \
        in dq["logging_gaps"]
    assert dq["play_drop_platform"] == bug["platform"]
    assert dq["play_drop_start"] == bug["start"] and dq["play_drop_end"] == bug["end"]
    assert dq["play_drop_depth"] == pytest.approx(bug["play_drop"], abs=0.1)
