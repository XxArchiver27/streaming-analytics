# %% [markdown]
# # 04. Повышение цен: квазиэксперимент (difference-in-differences)
#
# **Контекст.** Осенью 2025 года в части регионов подняли цены на подписку. Рандомизированного
# теста не было, поэтому эффект на отток оцениваем методом разности разностей: регионы
# с повышением сравниваем с остальными до и после.
#
# **Вопросы:** где и когда изменилась цена? Насколько вырос отток? Окупилось ли повышение?

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from streaming_analytics.abkit import did
from streaming_analytics.analysis import PALETTE, q, record, save_fig, setup_style

setup_style()

# %% [markdown]
# ## 1. Находим регионы и дату изменения цены по данным платежей

# %%
prices = q("""
    select u.region as region, toStartOfMonth(p.paid_date) as month,
           s.plan as plan, avg(p.amount_rub) as price
    from stg.stg_payments as p
    inner join stg.stg_users as u on p.user_id = u.user_id
    inner join stg.stg_subscriptions as s on p.sub_id = s.sub_id
    where s.plan = 'standard' and not p.is_refund
    group by region, month, plan order by region, month
""")
prices["month"] = pd.to_datetime(prices["month"])
wide = prices.pivot(index="month", columns="region", values="price")
change = wide.pct_change()
jumps = change.stack()[lambda s: s > 0.05].reset_index()
jumps.columns = ["month", "region", "price_change"]
jumps

# %%
treated_regions = sorted(jumps["region"].unique())
change_month = jumps["month"].min()
print("Регионы с повышением:", treated_regions, "с", change_month.date())
fig, ax = plt.subplots()
for r in wide.columns:
    ax.plot(wide.index, wide[r], color=PALETTE[1] if r in treated_regions else "#9c9c9c",
            linewidth=2 if r in treated_regions else 1)
ax.set_title("Средняя цена тарифа standard, ₽ (оранжевым — регионы с повышением)")
save_fig(fig, "04_prices")

# %% [markdown]
# ## 2. Панель: платил в месяце m → ушёл ли в m+1

# %%
panel = q("""
    with pay as (
        select user_id, toStartOfMonth(paid_date) as month
        from stg.stg_payments where not is_refund group by user_id, month
    )
    select p.user_id as user_id, p.month as month, u.region as region,
           u.channel as channel, u.platform as platform,
           (p.user_id, addMonths(p.month, 1)) not in (select user_id, month from pay) as churned
    from pay as p inner join stg.stg_users as u on p.user_id = u.user_id
    where p.month between '2025-01-01' and '2026-10-01'
""")
panel["month"] = pd.to_datetime(panel["month"])
panel["churned"] = panel["churned"].astype(int)
panel["treated"] = panel["region"].isin(treated_regions)
# Отток в месяце m решается при продлении в m+1, поэтому «после» — с месяца перед повышением.
panel["post"] = panel["month"] >= change_month - pd.DateOffset(months=1)
rates = panel.groupby(["month", "treated"])["churned"].mean().unstack()
rates.columns = ["control", "treated"]
fig, ax = plt.subplots()
ax.plot(rates.index, rates["treated"], label="Регионы с повышением", color=PALETTE[1])
ax.plot(rates.index, rates["control"], label="Остальные регионы", color=PALETTE[0])
ax.axvline(change_month - pd.DateOffset(months=1), color="#666666", linestyle="--", linewidth=1)
ax.set_title("Месячный отток платящих")
ax.legend()
save_fig(fig, "04_churn_trends")

# %% [markdown]
# ## 3. Проверка параллельных трендов (event study)
# Коэффициенты «группа × месяц относительно повышения» до повышения должны быть около нуля.

# %%
panel["rel"] = ((panel["month"].dt.year - change_month.year) * 12
                + panel["month"].dt.month - change_month.month + 1).clip(-8, 8)
leads_lags = [k for k in sorted(panel["rel"].unique()) if k != -1]
for k in leads_lags:
    panel[f"d_{k + 10}"] = ((panel["rel"] == k) & panel["treated"]).astype(int)
dummies = " + ".join(f"d_{k + 10}" for k in leads_lags)
es = smf.ols(f"churned ~ treated + C(rel) + {dummies}", data=panel).fit(
    cov_type="cluster", cov_kwds={"groups": panel["user_id"]})
names = [f"d_{k + 10}" for k in leads_lags]
coef = es.params[names]
ci = es.conf_int().loc[names]
rel = leads_lags
fig, ax = plt.subplots()
ax.errorbar(rel, coef.values, yerr=[coef - ci[0], ci[1] - coef], fmt="o", color=PALETTE[0],
            capsize=3)
ax.axhline(0, color="#666666", linewidth=1)
ax.axvline(-0.5, color="#666666", linestyle="--", linewidth=1)
ax.set_xlabel("Месяц относительно повышения")
ax.set_title("Event study: разница в оттоке, группа с повышением минус контроль")
save_fig(fig, "04_event_study")
# Отдельные месяцы шумные (SE разницы ≈ 0,8 п.п. при ~2,5 тыс. платящих в группе), поэтому
# формальная проверка — различие линейных трендов групп в предпериоде.
pre_df = panel[~panel["post"]].assign(t=lambda d: d["rel"].astype(float))
trend = smf.ols("churned ~ treated * t", data=pre_df).fit(
    cov_type="cluster", cov_kwds={"groups": pre_df["user_id"]})
slope_diff, slope_p = trend.params["treated[T.True]:t"], trend.pvalues["treated[T.True]:t"]
pre_ok = bool(slope_p > 0.05)
print(f"Разница наклонов в предпериоде: {slope_diff:+.4f} в месяц, p = {slope_p:.2f} → "
      f"{'тренды параллельны' if pre_ok else 'тренды расходятся'}")

# %% [markdown]
# ## 4. Оценка DiD

# %%
res = did(panel, "churned", "treated", "post", cluster_col="user_id",
          controls=["C(channel)", "C(platform)", "C(region)", "C(month)"],
          absorb_main=True)
base_churn = panel[panel["treated"] & ~panel["post"]]["churned"].mean()
print(f"Отток в группе до повышения {base_churn:.2%}; рост на {res.effect:.2%} "
      f"(95% ДИ {res.ci_low:.2%} … {res.ci_high:.2%}), p = {res.p_value:.2g}")

# %% [markdown]
# ## 5. Окупилось ли повышение?
# Сравниваем выручку на платящего (рост цены) и число платящих (отток) в группе
# с повышением относительно контроля: DiD на логарифме месячной выручки региона.

# %%
rev = q("""
    select u.region as region, toStartOfMonth(p.paid_date) as month,
           sum(p.net_amount_rub) as revenue, uniqExact(p.user_id) as payers
    from stg.stg_payments as p inner join stg.stg_users as u on p.user_id = u.user_id
    where p.paid_date between '2025-01-01' and '2026-11-30'
    group by region, month
""")
rev["month"] = pd.to_datetime(rev["month"])
rev["treated"] = rev["region"].isin(treated_regions)
rev["post"] = rev["month"] >= change_month
rev["log_revenue"] = np.log(rev["revenue"])
rev["log_payers"] = np.log(rev["payers"])
rev_did = did(rev, "log_revenue", "treated", "post", cluster_col="region",
              controls=["C(region)", "C(month)"], absorb_main=True)
pay_did = did(rev, "log_payers", "treated", "post", cluster_col="region",
              controls=["C(region)", "C(month)"], absorb_main=True)
print(f"Выручка: {np.expm1(rev_did.effect):+.1%}; платящие: {np.expm1(pay_did.effect):+.1%}")

# %%
record("price_increase", treated_regions=treated_regions, change_month=change_month,
       price_change=float(jumps["price_change"].mean()), base_churn=base_churn,
       churn_did=res.effect, churn_did_ci=[res.ci_low, res.ci_high], churn_did_p=res.p_value,
       churn_relative=res.effect / base_churn, pretrends_ok=pre_ok, pretrend_slope_p=slope_p,
       revenue_effect=float(np.expm1(rev_did.effect)),
       payers_effect=float(np.expm1(pay_did.effect)));

# %% [markdown]
# ## Выводы
#
# * Цены выросли примерно на 20% в трёх регионах; остальные регионы служат контролем.
# * До повышения тренды оттока в группах параллельны, что делает оценку DiD правдоподобной.
# * Повышение заметно увеличило месячный отток. Выручку в моменте оно поднимает, но база
#   платящих сокращается, и с каждым месяцем выигрыш тает.
# * **Рекомендация:** не распространять повышение на остальные регионы в текущем виде;
#   протестировать рандомизированно более мягкий шаг цены или повышение только для новых
#   подписчиков, с удержанием старых на прежнем тарифе.
#
# *Ограничения:* регионы не случайны, при 8 регионах кластеризация по региону ненадёжна,
# поэтому основная оценка — на уровне пользователя с кластеризацией по пользователю.
