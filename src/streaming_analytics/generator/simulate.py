"""Simulator of the fictional online cinema «Кадр».

All randomness flows from one numpy Generator seeded from settings, so the same seed produces
identical tables. Effects listed in generator/effects.yaml are injected here; analysis notebooks
must rediscover them without reading that file.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DAY = pd.Timedelta(days=1)

APP_VERSIONS = [  # (release date, version) — shared by all platforms
    ("2024-01-01", "5.0.0"),
    ("2024-07-01", "5.1.0"),
    ("2025-01-15", "5.2.0"),
    ("2025-08-01", "5.3.0"),
    ("2026-02-12", "5.4.0"),
    ("2026-02-23", "5.4.1"),
    ("2026-07-01", "5.5.0"),
]


@dataclass
class World:
    params: dict
    effects: dict
    start: pd.Timestamp
    end: pd.Timestamp
    rng: np.random.Generator


def app_version_at(ts: pd.Series) -> pd.Series:
    dates = pd.to_datetime([d for d, _ in APP_VERSIONS])
    idx = np.searchsorted(dates.values, ts.values.astype("datetime64[ns]"), side="right") - 1
    versions = np.array([v for _, v in APP_VERSIONS])
    return pd.Series(versions[np.clip(idx, 0, len(versions) - 1)], index=ts.index)


def _choice(rng, mapping: dict, n: int, idx: int | None = None):
    keys = list(mapping)
    p = np.array([v[idx] if idx is not None else v for v in mapping.values()], float)
    return rng.choice(keys, size=n, p=p / p.sum())


# ----------------------------------------------------------------------------------- users
def simulate_users(w: World, n_users: int, hits: set[pd.Timestamp]) -> pd.DataFrame:
    rng, p = w.rng, w.params
    days = pd.date_range(w.start, w.end, freq="D")
    t = np.arange(len(days)) / 365.0
    lam = (1 + p["growth_per_year"]) ** t
    lam *= np.where(days.dayofweek >= 4, 1.15, 1.0)                      # пятница–воскресенье
    lam *= np.where((days.month == 1) & (days.day <= 10), 1.6, 1.0)       # новогодние каникулы
    lam *= np.where(days.month.isin([6, 7, 8]), 0.9, 1.0)                 # летний спад
    hit_days = np.zeros(len(days), bool)
    for h in hits:                                                        # неделя выхода хита
        hit_days |= (days >= h - pd.Timedelta(days=6)) & (days <= h)
    lam *= np.where(hit_days, p["hit_install_boost"], 1.0)
    counts = rng.multinomial(n_users, lam / lam.sum())
    day_idx = np.repeat(np.arange(len(days)), counts)
    secs = rng.integers(0, 86400, n_users)
    install_ts = days.values[day_idx] + secs.astype("timedelta64[s]")

    users = pd.DataFrame({
        "user_id": np.arange(1, n_users + 1, dtype=np.int64),
        "install_ts": pd.to_datetime(install_ts),
        "platform": _choice(rng, p["platforms"], n_users),
        "region": _choice(rng, p["regions"], n_users),
        "channel": _choice(rng, p["channels"], n_users, idx=0),
    })
    users = users.sort_values("install_ts").reset_index(drop=True)
    users["user_id"] = np.arange(1, n_users + 1, dtype=np.int64)
    # Скрытые характеристики: активность и тяга к неанглоязычному контенту.
    users["_activity"] = rng.lognormal(0.0, 0.5, n_users)
    users["_nonen_pref"] = rng.beta(1.5, 4.0, n_users)
    users["pre_install_visits"] = rng.poisson(0.5 + 2.0 * users["_activity"])
    users["app_version"] = app_version_at(users["install_ts"])
    return users


# ---------------------------------------------------------------------------- experiment
def assign_experiment(w: World, users: pd.DataFrame) -> pd.DataFrame:
    e = w.effects["onboarding_experiment"]
    start, end = pd.Timestamp(e["start"]), pd.Timestamp(e["end"]) + DAY
    m = (users["install_ts"] >= start) & (users["install_ts"] < end)
    sub = users.loc[m, ["user_id", "install_ts"]].copy()
    sub["experiment_id"] = e["experiment_id"]
    sub["variant"] = np.where(w.rng.random(len(sub)) < 0.5, "control", "treatment")
    sub["assigned_ts"] = sub["install_ts"]
    return sub[["user_id", "experiment_id", "variant", "assigned_ts"]].reset_index(drop=True)


# -------------------------------------------------------------------------------- funnel
def simulate_funnel(w: World, users: pd.DataFrame, assignments: pd.DataFrame) -> pd.DataFrame:
    rng, f = w.rng, w.params["funnel"]
    n = len(users)
    act = users["_activity"].to_numpy()
    lift = np.clip(act, 0.3, 3.0) ** 0.5
    lift /= lift.mean()
    viewed = rng.random(n) < f["onboarding_view"]
    completed = viewed & (rng.random(n) < f["onboarding_complete"])
    registered = completed & (rng.random(n) < np.clip(f["registration"] * lift, 0, 0.98))
    p_trial = np.full(n, f["trial_start"], float)
    treated = users["user_id"].isin(
        assignments.loc[assignments["variant"] == "treatment", "user_id"]).to_numpy()
    base_install_to_trial = (f["onboarding_view"] * f["onboarding_complete"]
                             * f["registration"] * f["trial_start"])
    uplift = w.effects["onboarding_experiment"]["trial_uplift_abs"]
    p_trial[treated] *= (base_install_to_trial + uplift) / base_install_to_trial
    trial = registered & (rng.random(n) < np.clip(p_trial * lift, 0, 0.98))

    t0 = users["install_ts"]
    out = users[["user_id"]].copy()
    out["onboarding_view_ts"] = t0 + pd.to_timedelta(rng.integers(5, 120, n), unit="s")
    out["onboarding_complete_ts"] = out["onboarding_view_ts"] + pd.to_timedelta(
        rng.integers(20, 300, n), unit="s")
    out["registration_ts"] = out["onboarding_complete_ts"] + pd.to_timedelta(
        rng.exponential(1800, n).astype(int), unit="s")
    out["trial_start_ts"] = out["registration_ts"] + pd.to_timedelta(
        rng.exponential(0.7 * 86400, n).astype(int), unit="s")
    out.loc[~viewed, "onboarding_view_ts"] = pd.NaT
    out.loc[~completed, "onboarding_complete_ts"] = pd.NaT
    out.loc[~registered, "registration_ts"] = pd.NaT
    out.loc[~trial, "trial_start_ts"] = pd.NaT
    out.loc[out["trial_start_ts"] > w.end, "trial_start_ts"] = pd.NaT
    return out


# ------------------------------------------------------------------------- subscriptions
def simulate_subscriptions(w: World, users: pd.DataFrame, funnel: pd.DataFrame
                           ) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng, p, e = w.rng, w.params, w.effects
    plans = p["plans"]
    plan_names = list(plans)
    plan_p = np.array([v[0] for v in plans.values()])
    pi = e["price_increase"]
    pi_date, pi_regions = pd.Timestamp(pi["date"]), set(pi["regions"])
    bad = e["bad_channel"]

    u = users.set_index("user_id")
    trial_users = funnel.dropna(subset=["trial_start_ts"])
    subs, pays = [], []
    sub_id = pay_id = 0
    end = w.end + DAY

    def price(plan: str, region: str, ts: pd.Timestamp) -> float:
        base = plans[plan][1]
        if region in pi_regions and ts >= pi_date:
            return float(round(base * pi["price_multiplier"]))
        return float(base)

    for uid, t_start in zip(trial_users["user_id"].to_numpy(), trial_users["trial_start_ts"]):
        info = u.loc[uid]
        act = info["_activity"]
        nonen = info["_nonen_pref"] > 0.4
        t_end = t_start + pd.Timedelta(days=p["trial_days"])
        sub_id += 1
        p_paid = p["funnel"]["trial_to_paid"] * min(act, 2.5) ** 0.3
        if info["channel"] == bad["channel"]:
            p_paid *= bad["paid_multiplier"]
        converts = rng.random() < min(p_paid, 0.95) and t_end < end
        subs.append((sub_id, uid, "trial", 0.0, t_start, min(t_end, end), True,
                     "converted" if converts else ("active" if t_end >= end else "expired"),
                     None))
        if not converts:
            continue
        spell_start = t_end
        plan = rng.choice(plan_names, p=plan_p)
        while spell_start < end:
            sub_id += 1
            cur_sub = sub_id
            ts = spell_start
            cancelled_at = None
            while ts < end:
                pay_id += 1
                amount = price(plan, info["region"], ts)
                refund = rng.random() < p["refund_rate"]
                pays.append((pay_id, uid, cur_sub, ts, amount, refund))
                nxt = ts + pd.DateOffset(months=1)
                h = p["monthly_churn"] * act ** -0.4
                if info["channel"] == bad["channel"]:
                    h *= bad["churn_multiplier"]
                if nonen:
                    h *= e["non_english_viewers"]["churn_multiplier"]
                if info["region"] in pi_regions and nxt >= pi_date:
                    h *= pi["churn_multiplier"]
                if refund or rng.random() < min(h, 0.9):
                    cancelled_at = nxt
                    break
                ts = nxt
            spell_end = min(cancelled_at, end) if cancelled_at is not None else end
            status = "cancelled" if cancelled_at is not None and cancelled_at < end else "active"
            reason = None
            if status == "cancelled":
                reason = rng.choice(["price", "no_content", "technical", "other"],
                                    p=[0.35, 0.35, 0.1, 0.2])
            subs.append((cur_sub, uid, plan, amount, spell_start, spell_end, False, status,
                         reason))
            if status != "cancelled" or rng.random() >= p["reactivation_prob"]:
                break
            spell_start = cancelled_at + pd.Timedelta(days=int(rng.integers(30, 180)))

    subs_df = pd.DataFrame(subs, columns=["sub_id", "user_id", "plan", "price_rub", "start_ts",
                                          "end_ts", "is_trial", "status", "cancel_reason"])
    pays_df = pd.DataFrame(pays, columns=["payment_id", "user_id", "sub_id", "paid_ts",
                                          "amount_rub", "is_refund"])
    return subs_df, pays_df


# --------------------------------------------------------------------------------- views
def simulate_views(w: World, users: pd.DataFrame, subs: pd.DataFrame, pop: pd.DataFrame
                   ) -> pd.DataFrame:
    rng, p = w.rng, w.params
    u = users.set_index("user_id")
    s = subs.copy()
    dur_days = (s["end_ts"] - s["start_ts"]).dt.total_seconds() / 86400
    act = u.loc[s["user_id"], "_activity"].to_numpy()
    n_sess = rng.poisson(p["sessions_per_month"] * act * dur_days.to_numpy() / 30)
    rep = np.repeat(np.arange(len(s)), n_sess)
    starts = s["start_ts"].to_numpy()[rep]
    span = (s["end_ts"] - s["start_ts"]).to_numpy()[rep].astype("timedelta64[s]").astype(float)
    ts = starts + (rng.random(len(rep)) * span).astype("timedelta64[s]")
    views = pd.DataFrame({"user_id": s["user_id"].to_numpy()[rep], "started_ts": ts})
    views["week"] = views["started_ts"].dt.to_period("W-SUN").dt.end_time.dt.normalize()

    weeks = np.sort(pop["week"].unique())
    # Неделя без данных о популярности → ближайшая предыдущая (или первая доступная).
    wk_idx = np.searchsorted(weeks, views["week"].values, side="right") - 1
    views["pop_week"] = weeks[np.clip(wk_idx, 0, len(weeks) - 1)]
    pref = u.loc[views["user_id"], "_nonen_pref"].to_numpy()

    title = np.empty(len(views), dtype=object)
    runtime = np.empty(len(views), float)
    for wk, idx in views.groupby("pop_week").indices.items():
        pw = pop[pop["week"] == wk]
        en, ne = pw[pw["is_english"]], pw[~pw["is_english"]]
        w_en, w_ne = en["weight"].sum(), ne["weight"].sum()
        pr = pref[idx]
        if w_ne == 0 or len(ne) == 0:
            pick_ne = np.zeros(len(idx), bool)
        elif w_en == 0 or len(en) == 0:
            pick_ne = np.ones(len(idx), bool)
        else:
            p_ne = pr * w_ne / (pr * w_ne + (1 - pr) * w_en)
            pick_ne = rng.random(len(idx)) < p_ne
        for grp, mask in ((ne, pick_ne), (en, ~pick_ne)):
            k = int(mask.sum())
            if k == 0:
                continue
            ch = rng.choice(len(grp), size=k, p=(grp["weight"] / grp["weight"].sum()).to_numpy())
            title[idx[mask]] = grp["title_key"].to_numpy()[ch]
            runtime[idx[mask]] = grp["runtime_hours"].to_numpy()[ch]
    views["title_key"] = title
    max_min = np.minimum(runtime * 60, 240)
    views["minutes_watched"] = np.round(np.minimum(rng.gamma(2.0, 22.0, len(views)), max_min), 1)
    views["device"] = u.loc[views["user_id"], "platform"].to_numpy()
    views = views.sort_values("started_ts").reset_index(drop=True)
    views["view_id"] = np.arange(1, len(views) + 1, dtype=np.int64)

    bug = w.effects["release_bug"]
    b0, b1 = pd.Timestamp(bug["start"]), pd.Timestamp(bug["end"]) + DAY
    in_bug = ((views["device"] == bug["platform"]) & (views["started_ts"] >= b0)
              & (views["started_ts"] < b1))
    failed = in_bug & (rng.random(len(views)) < bug["play_drop"])
    views["_failed_play"] = failed
    return views[["view_id", "user_id", "title_key", "started_ts", "minutes_watched", "device",
                  "_failed_play"]]


# ---------------------------------------------------------------------------- app events
def build_app_events(w: World, users: pd.DataFrame, funnel: pd.DataFrame,
                     views: pd.DataFrame) -> pd.DataFrame:
    rng = w.rng
    plat = users.set_index("user_id")["platform"]
    parts = [pd.DataFrame({"user_id": users["user_id"], "event_ts": users["install_ts"],
                           "event_name": "install", "screen": "store"})]
    for col, name, screen in [("onboarding_view_ts", "onboarding_view", "onboarding"),
                              ("onboarding_complete_ts", "onboarding_complete", "onboarding"),
                              ("registration_ts", "registration", "auth"),
                              ("trial_start_ts", "trial_start", "paywall")]:
        f = funnel.dropna(subset=[col])
        parts.append(pd.DataFrame({"user_id": f["user_id"], "event_ts": f[col],
                                   "event_name": name, "screen": screen}))
    # Перед каждым просмотром — открытие карточки тайтла; иногда — поиск.
    tv = views[["user_id", "started_ts"]]
    parts.append(pd.DataFrame({"user_id": tv["user_id"],
                               "event_ts": tv["started_ts"] - pd.Timedelta(seconds=40),
                               "event_name": "title_view", "screen": "title_card"}))
    # Карточки, открытые без запуска просмотра (пролистал, не понравилось).
    browse = tv.loc[np.repeat(tv.index, rng.poisson(0.6, len(tv)))]
    parts.append(pd.DataFrame({"user_id": browse["user_id"].to_numpy(),
                               "event_ts": browse["started_ts"].to_numpy()
                               - pd.to_timedelta(rng.integers(60, 1800, len(browse)), unit="s"),
                               "event_name": "title_view", "screen": "title_card"}))
    srch = tv[rng.random(len(tv)) < 0.4]
    parts.append(pd.DataFrame({"user_id": srch["user_id"],
                               "event_ts": srch["started_ts"] - pd.Timedelta(seconds=90),
                               "event_name": "search", "screen": "search"}))
    ok = views[~views["_failed_play"]]
    parts.append(pd.DataFrame({"user_id": ok["user_id"], "event_ts": ok["started_ts"],
                               "event_name": "play", "screen": "player"}))
    ev = pd.concat(parts, ignore_index=True)
    ev = ev[ev["event_ts"] <= w.end + DAY]
    ev["platform"] = plat.loc[ev["user_id"]].to_numpy()
    ev["app_version"] = app_version_at(ev["event_ts"]).to_numpy()
    ev = ev.sort_values("event_ts").reset_index(drop=True)
    ev["event_id"] = np.arange(1, len(ev) + 1, dtype=np.int64)

    inc = w.effects["data_incidents"]
    d0 = pd.Timestamp(inc["duplicate_events_date"])
    day = ev[(ev["event_ts"] >= d0) & (ev["event_ts"] < d0 + DAY)]
    dup = day.sample(frac=inc["duplicate_share"], random_state=int(rng.integers(1 << 31)))
    m0 = pd.Timestamp(inc["missing_platform_date"])
    lost = ((ev["platform"] == inc["missing_platform"]) & (ev["event_ts"] >= m0)
            & (ev["event_ts"] < m0 + DAY))
    ev = pd.concat([ev[~lost], dup], ignore_index=True).sort_values(["event_ts", "event_id"])
    return ev[["event_id", "user_id", "event_ts", "event_name", "platform", "app_version",
               "screen"]].reset_index(drop=True)


# ----------------------------------------------------------------------------- marketing
def simulate_marketing(w: World, users: pd.DataFrame) -> pd.DataFrame:
    rng, ch = w.rng, w.params["channels"]
    d = users.assign(date=users["install_ts"].dt.normalize())
    inst = d.groupby(["date", "channel"]).size().rename("installs").reset_index()
    full = pd.MultiIndex.from_product(
        [pd.date_range(w.start, w.end, freq="D"), [c for c, v in ch.items() if v[1] > 0]],
        names=["date", "channel"]).to_frame(index=False)
    m = full.merge(inst, on=["date", "channel"], how="left").fillna({"installs": 0})
    cac = m["channel"].map({c: v[1] for c, v in ch.items()})
    m["spend_rub"] = np.round(m["installs"] * cac * rng.lognormal(0, 0.15, len(m)), 2)
    cpm = m["channel"].map({"search_ads": 350, "social": 220, "tv_promo": 900,
                            "cpa_network": 150}).astype(float)
    m["impressions"] = (m["spend_rub"] / cpm * 1000).round().astype(np.int64)
    m["clicks"] = (m["impressions"] * rng.uniform(0.008, 0.03, len(m))).round().astype(np.int64)
    return m[["date", "channel", "spend_rub", "impressions", "clicks"]]
