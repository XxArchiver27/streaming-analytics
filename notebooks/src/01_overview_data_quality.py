# %% [markdown]
# # 01. Обзор продукта и качество данных
#
# **Вопрос:** как растёт онлайн-кинотеатр «Кадр» и можно ли доверять данным событий?
#
# Источник — витрины dbt в ClickHouse (`marts.*`) и staging-слой. Данные «Кадра» смоделированы
# (см. README, раздел «Что реально, что смоделировано»); здесь они анализируются так, будто
# пришли из продакшена: без знания о том, какие инциденты заложены.

# %%
import matplotlib.pyplot as plt
import pandas as pd

from streaming_analytics.analysis import PLATFORM_COLORS, q, record, save_fig, setup_style

setup_style()

# %% [markdown]
# ## 1. Ключевые метрики: DAU / WAU / MAU, stickiness, выручка

# %%
daily = q("""
    select date, sum(dau) as dau, sum(plays) as plays
    from marts.fct_daily_activity group by date order by date
""")
mau = q("""
    select toStartOfMonth(event_date) as month, uniqExact(user_id) as mau
    from stg.stg_app_events
    where event_name != 'install'
    group by month order by month
""")
dau_m = daily.assign(month=pd.to_datetime(daily["date"]).dt.to_period("M").dt.to_timestamp()) \
    .groupby("month", as_index=False)["dau"].mean().rename(columns={"dau": "avg_dau"})
kpi = mau.assign(month=pd.to_datetime(mau["month"])).merge(dau_m, on="month")
kpi["stickiness"] = kpi["avg_dau"] / kpi["mau"]
revenue = q("""
    select toStartOfMonth(paid_date) as month, sum(net_amount_rub) as revenue,
           uniqExact(user_id) as payers
    from stg.stg_payments group by month order by month
""")
revenue["arppu"] = revenue["revenue"] / revenue["payers"]
kpi.tail(6)

# %%
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
full = kpi[kpi["month"] < kpi["month"].max()]  # последний месяц неполный
axes[0].plot(full["month"], full["mau"], label="MAU")
axes[0].plot(full["month"], full["avg_dau"], label="Средний DAU")
axes[0].set_title("Аудитория растёт: MAU и средний DAU")
axes[0].legend()
rev = revenue[pd.to_datetime(revenue["month"]) < kpi["month"].max()]
axes[1].bar(pd.to_datetime(rev["month"]), rev["revenue"] / 1e6, width=20, color="#257de0")
axes[1].set_title("Выручка, млн ₽ в месяц")
save_fig(fig, "01_kpi")

# %%
last = full.iloc[-1]
record("overview", last_full_month=last["month"], mau=last["mau"], avg_dau=last["avg_dau"],
       stickiness=last["stickiness"],
       revenue_last_month=float(rev.iloc[-1]["revenue"]),
       arppu_last_month=float(rev.iloc[-1]["arppu"]))

# %% [markdown]
# ## 2. Проверки качества данных
#
# ### 2.1 Дубли событий
# В staging дубли удаляются по `event_id`. Ищем, когда они появлялись в сыром слое.

# %%
dups = q("""
    select toDate(event_ts, 'Europe/Moscow') as date, count() - uniqExact(event_id) as duplicates,
           count() as events
    from raw.kadr_app_events group by date having duplicates > 0 order by duplicates desc
""")
dups

# %%
record("data_quality", duplicate_dates=dups["date"].astype(str).tolist(),
       duplicate_rows=int(dups["duplicates"].sum()))

# %% [markdown]
# ### 2.2 Провалы в логировании по платформам
# Сравниваем число событий платформы с её средним за 7 предыдущих дней.

# %%
plat = q("""
    select event_date as date, platform, count() as events
    from stg.stg_app_events group by date, platform order by date
""")
plat["date"] = pd.to_datetime(plat["date"])
plat = plat[plat["date"] < plat["date"].max()]
plat["prev7"] = plat.groupby("platform")["events"].transform(
    lambda s: s.shift(1).rolling(7).mean())
plat["ratio"] = plat["events"] / plat["prev7"]
gaps = plat[plat["ratio"] < 0.4].sort_values("ratio")
gaps

# %%
record("data_quality",
       logging_gaps=[{"date": d.date().isoformat(), "platform": p}
                     for d, p in zip(gaps["date"], gaps["platform"])])

# %% [markdown]
# ### 2.3 Аномалия в продуктовой метрике: доля открытий карточки, дошедших до просмотра
# `play / title_view` по платформам и версиям — классическая проверка после релиза.

# %%
conv = q("""
    select event_date as date, platform, any(app_version) as version,
           countIf(event_name = 'play') / countIf(event_name = 'title_view') as play_rate,
           countIf(event_name = 'title_view') as title_views
    from stg.stg_app_events
    where event_name in ('play', 'title_view')
    group by date, platform order by date
""")
conv["date"] = pd.to_datetime(conv["date"])
fig, ax = plt.subplots(figsize=(12, 4))
for p, g in conv.groupby("platform"):
    g = g[(g["date"] >= "2026-01-15") & (g["date"] <= "2026-03-20")]
    ax.plot(g["date"], g["play_rate"], label=p, color=PLATFORM_COLORS[p])
ax.set_title("Доля открытий карточки, закончившихся запуском плеера")
ax.legend(ncol=4)
save_fig(fig, "01_play_rate")

# %%
# База — скользящая медиана за 28 предыдущих дней; ищем самую длинную серию дней с падением
# больше 25% на достаточном объёме (≥ 300 открытий карточки в день).
conv = conv.sort_values(["platform", "date"])
conv["baseline"] = conv.groupby("platform")["play_rate"].transform(
    lambda s: s.shift(1).rolling(28, min_periods=14).median())
conv["drop"] = 1 - conv["play_rate"] / conv["baseline"]
conv["flag"] = (conv["drop"] > 0.25) & (conv["title_views"] >= 300)
conv["run"] = (conv["flag"] != conv.groupby("platform")["flag"].shift()).cumsum()
runs = (conv[conv["flag"]].groupby(["platform", "run"])
        .agg(start=("date", "min"), end=("date", "max"), days=("date", "size"),
             depth=("drop", "mean")).reset_index().sort_values("days", ascending=False))
bad_run = runs.iloc[0] if len(runs) else None
runs.head()
by_version = q("""
    select platform, app_version,
           countIf(event_name = 'play') / countIf(event_name = 'title_view') as play_rate,
           countIf(event_name = 'title_view') as title_views
    from stg.stg_app_events
    where event_name in ('play', 'title_view') and event_date between '2026-02-01' and '2026-03-10'
    group by platform, app_version order by platform, app_version
""")
by_version

# %%
record("data_quality",
       play_drop_platform=None if bad_run is None else bad_run["platform"],
       play_drop_start=None if bad_run is None else bad_run["start"],
       play_drop_end=None if bad_run is None else bad_run["end"],
       play_drop_depth=0.0 if bad_run is None else bad_run["depth"])

# %% [markdown]
# ## Выводы
#
# * Аудитория и выручка растут; сезонные пики — новогодние каникулы и недели выхода хитов.
# * В сыром слое найдены дубли событий за один день — dbt удаляет их, а тест
#   `assert_raw_event_duplicates` сигналит о повторении.
# * Один день без событий одной из платформ: метрики DAU за этот день занижены, в отчётах
#   его нужно помечать (тест `assert_no_missing_event_days`).
# * После релиза одной из версий Android доля запусков плеера резко упала на неделю, а со
#   следующим патчем вернулась к норме — признак бага в плеере. Такие провалы стоит ловить
#   алертом на метрике `play / title_view` по версиям.
