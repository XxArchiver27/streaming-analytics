import hashlib
from pathlib import Path

import pandas as pd
import pytest

from streaming_analytics.config import load_settings
from streaming_analytics.generator.run import generate
from streaming_analytics.ingestion.netflix import read_top10_global

FIX = Path(__file__).parent / "fixtures"
N = 3000


@pytest.fixture(scope="module")
def content_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("content")
    g = read_top10_global(FIX / "all_weeks_global_sample.tsv")
    g.to_parquet(d / "top10_global.parquet")
    g["title_key"] = g["content_type"] + ":" + g["show_title"]
    dim = g.drop_duplicates("title_key")[["title_key", "runtime"]]
    dim = dim.rename(columns={"runtime": "runtime_hours"})
    dim.to_parquet(d / "dim_title.parquet")
    return d


@pytest.fixture(scope="module")
def run(content_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp("kadr")
    generate(load_settings(), content_dir, out, mode="demo", n_users=N)
    return {p.stem: pd.read_parquet(p) for p in out.glob("*.parquet")}, out


def _digest(df: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()


def test_same_seed_same_data(content_dir, run, tmp_path):
    tables, _ = run
    generate(load_settings(), content_dir, tmp_path, mode="demo", n_users=N)
    for name in ("users", "payments", "views"):
        assert _digest(pd.read_parquet(tmp_path / f"{name}.parquet")) == _digest(tables[name])


def test_user_count(run):
    assert len(run[0]["users"]) == N


def test_funnel_is_monotonic(run):
    ev = run[0]["app_events"].drop_duplicates("event_id")
    users = ev.groupby("event_name")["user_id"].nunique()
    assert users["trial_start"] <= users["registration"] <= users["onboarding_view"]
    assert users["registration"] <= users["install"]
    subs = run[0]["subscriptions"]
    paid_users = subs.loc[~subs["is_trial"], "user_id"].nunique()
    assert paid_users <= subs.loc[subs["is_trial"], "user_id"].nunique()


def test_every_payment_has_subscription(run):
    pays, subs = run[0]["payments"], run[0]["subscriptions"]
    assert pays["sub_id"].isin(subs["sub_id"]).all()


def test_experiment_split(run):
    a = run[0]["experiment_assignments"]
    assert len(a) > 0
    share = (a["variant"] == "treatment").mean()
    assert 0.45 < share < 0.55


def test_price_increase_only_in_group_a_after_date(run):
    pays = run[0]["payments"].merge(run[0]["users"][["user_id", "region"]], on="user_id")
    base_prices = {299.0, 449.0, 649.0}
    raised = pays[~pays["amount_rub"].isin(base_prices)]
    assert len(raised) > 0
    assert raised["region"].isin(["Центр", "Северо-Запад", "Урал"]).all()
    assert (raised["paid_ts"] >= "2025-09-01").all()


def test_duplicates_only_on_incident_day(run):
    ev = run[0]["app_events"]
    dups = ev[ev.duplicated("event_id", keep=False)]
    assert len(dups) > 0
    assert (dups["event_ts"].dt.date.astype(str) == "2025-06-10").all()


def test_missing_android_day(run):
    ev = run[0]["app_events"]
    day = ev[ev["event_ts"].dt.date.astype(str) == "2025-11-02"]
    assert len(day) > 0 and (day["platform"] != "android").all()
