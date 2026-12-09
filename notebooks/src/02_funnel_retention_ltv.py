# %% [markdown]
# # 02. Воронка, удержание и LTV
#
# **Вопросы:** где теряются пользователи между установкой и оплатой? Как долго платят
# подписчики и отличаются ли каналы привлечения по качеству аудитории?

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from streaming_analytics.analysis import (
    CHANNEL_COLORS, SEQ_BLUES, q, record, save_fig, setup_style,
)

setup_style()

# %% [markdown]
# ## 1. Воронка установка → оплата

# %%
steps = ["onboarding_view", "onboarding_complete", "registration", "trial_start", "paid"]
f = q(f"""
    select count() as install, {", ".join(f"countIf({s}) as {s}" for s in steps)}
    from marts.fct_funnel where install_date < '2026-10-01'
""").T.rename(columns={0: "users"})
f["from_install"] = f["users"] / f.loc["install", "users"]
f["from_prev"] = f["users"] / f["users"].shift(1)
f

# %%
fig, ax = plt.subplots(figsize=(10, 3.8))
ax.barh(f.index[::-1], f["from_install"][::-1], color="#257de0", height=0.6)
for i, (v, s) in enumerate(zip(f["from_install"][::-1], f["from_prev"][::-1])):
    ax.text(v + 0.01, i, f"{v:.0%}" + ("" if np.isnan(s) else f"  (шаг {s:.0%})"),
            va="center", color="#191919")
ax.set_xlim(0, 1.15)
ax.set_title("Воронка: доля от установок (когорты до окт-2026)")
save_fig(fig, "02_funnel")

# %%
worst_step = f["from_prev"].iloc[1:].idxmin()
record("funnel", install_to_trial=f.loc["trial_start", "from_install"],
       install_to_paid=f.loc["paid", "from_install"],
       trial_to_paid=f.loc["paid", "users"] / f.loc["trial_start", "users"],
       weakest_step=worst_step)

# %% [markdown]
# ## 2. Когортное удержание платящих
# Когорта — месяц первой оплаты; пользователь «удержан» в месяце *k*, если в нём есть оплата.

# %%
ret = q("""
    select cohort_month, month_number, sum(active_payers) as payers
    from marts.fct_subscription_retention group by cohort_month, month_number
""")
size = ret[ret["month_number"] == 0].set_index("cohort_month")["payers"]
ret["retention"] = ret["payers"] / ret["cohort_month"].map(size)
# Месяц наблюдения должен быть закрыт: декабрь 2026 ещё не наступил полностью.
obs = pd.to_datetime(ret["cohort_month"]) + ret["month_number"].astype(int).map(
    lambda k: pd.DateOffset(months=k))
ret = ret[obs < pd.Timestamp("2026-12-01")]
heat = ret.pivot(index="cohort_month", columns="month_number", values="retention")
heat = heat.loc[pd.to_datetime(heat.index) >= "2024-06-01", list(range(0, 13))]

fig, ax = plt.subplots(figsize=(11, 7))
from matplotlib.colors import LinearSegmentedColormap
im = ax.imshow(heat.values, cmap=LinearSegmentedColormap.from_list("b", SEQ_BLUES),
               vmin=0, vmax=1, aspect="auto")
ax.set_yticks(range(len(heat)), [pd.Timestamp(d).strftime("%Y-%m") for d in heat.index])
ax.set_xticks(range(13))
ax.set_xlabel("Месяц с первой оплаты")
ax.grid(False)
for (i, j), v in np.ndenumerate(heat.values):
    if not np.isnan(v) and j in (1, 3, 6, 12):
        ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=7,
                color="white" if v > 0.55 else "#191919")
fig.colorbar(im, ax=ax, fraction=0.03, label="Доля платящих")
ax.set_title("Retention платящих по когортам")
save_fig(fig, "02_retention_heatmap")

# %% [markdown]
# ## 3. Удержание по каналам привлечения
# Сравниваем кривые удержания и проверяем различия моделью дискретного выживания
# (логит месячного оттока с поправкой на регион и платформу).

# %%
ch = q("""
    select channel, month_number, sum(active_payers) as payers
    from marts.fct_subscription_retention
    where cohort_month <= '2025-10-01'
    group by channel, month_number
""")
ch_size = ch[ch["month_number"] == 0].set_index("channel")["payers"]
ch["retention"] = ch["payers"] / ch["channel"].map(ch_size)
fig, ax = plt.subplots()
for c, g in ch[ch["month_number"] <= 12].sort_values("month_number").groupby("channel"):
    ax.plot(g["month_number"], g["retention"], label=c, color=CHANNEL_COLORS[c],
            marker="o", markersize=4)
ax.set_title("Удержание платящих по каналам (когорты до окт-2025)")
ax.set_xlabel("Месяц с первой оплаты")
ax.legend(ncol=5)
save_fig(fig, "02_retention_by_channel")
m6 = ch[ch["month_number"] == 6].set_index("channel")["retention"].sort_values()
m6

# %%
# Помесячная панель «платил в месяце m → платил ли в m+1» на уровне пользователя.
panel = q("""
    with pay as (
        select user_id, toStartOfMonth(paid_date) as month
        from stg.stg_payments where not is_refund group by user_id, month
    )
    select p.user_id as user_id, p.month as month, u.channel as channel, u.region as region,
           u.platform as platform,
           (p.user_id, addMonths(p.month, 1)) not in (select user_id, month from pay) as churned
    from pay as p inner join stg.stg_users as u on p.user_id = u.user_id
    where p.month < '2026-11-01'
""")
model = smf.logit("churned ~ C(channel, Treatment('organic')) + C(region) + C(platform)",
                  data=panel.assign(churned=panel["churned"].astype(int))).fit(disp=False)
coefs = model.params.filter(like="channel")
or_ = np.exp(coefs).rename(lambda s: s.split("T.")[1].rstrip("]"))
pv = model.pvalues.filter(like="channel").rename(lambda s: s.split("T.")[1].rstrip("]"))
churn_by_channel = panel.groupby("channel")["churned"].mean()
pd.DataFrame({"odds_ratio_vs_organic": or_, "p_value": pv}), churn_by_channel

# %%
record("retention", m6_by_channel=m6.to_dict(),
       monthly_churn_by_channel=churn_by_channel.to_dict(),
       churn_odds_ratio_vs_organic=or_.to_dict(), churn_or_p_value=pv.to_dict(),
       worst_channel=churn_by_channel.idxmax())

# %% [markdown]
# ## 4. LTV на установку по каналам

# %%
ltv = q("""
    select channel, month_number,
           sum(revenue) as revenue, any(installs_total) as installs
    from marts.fct_ltv as l
    inner join (
        select channel, sum(installs) as installs_total
        from (select distinct cohort_month, channel, installs from marts.fct_ltv
              where cohort_month between '2024-01-01' and '2025-05-01')
        group by channel
    ) as s using channel
    where cohort_month between '2024-01-01' and '2025-05-01'
    group by channel, month_number order by channel, month_number
""")
ltv["ltv"] = ltv.groupby("channel")["revenue"].cumsum() / ltv["installs"]
fig, ax = plt.subplots()
for c, g in ltv[ltv["month_number"] <= 18].groupby("channel"):
    ax.plot(g["month_number"], g["ltv"], label=c, color=CHANNEL_COLORS[c])
ax.set_title("Накопленный LTV на установку, ₽ (когорты янв-2024 – май-2025)")
ax.set_xlabel("Месяцев с установки")
ax.legend(ncol=5)
save_fig(fig, "02_ltv")
ltv12 = ltv[ltv["month_number"] == 12].set_index("channel")["ltv"].sort_values()
ltv12

# %%
record("ltv", ltv_12m_per_install=ltv12.to_dict())

# %% [markdown]
# ## Выводы
#
# * Самый слабый шаг воронки — переход регистрация → триал: здесь теряется больше всего
#   пользователей, именно его тестировали новым онбордингом (ноутбук 03).
# * Пользователи из `cpa_network` уходят заметно быстрее остальных каналов: шансы месячного
#   оттока в 1.8 раза выше, чем у органики, с поправкой на регион и платформу; к 6-му месяцу
#   остаётся ~43% платящих против ~60% в других каналах.
#   Следствие — низкий LTV канала (ноутбук 06 переводит это в юнит-экономику).
