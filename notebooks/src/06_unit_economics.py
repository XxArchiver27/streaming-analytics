# %% [markdown]
# # 06. Юнит-экономика каналов привлечения
#
# **Вопрос:** какие каналы окупаются и куда перераспределить маркетинговый бюджет?
#
# Метрики: CAC (стоимость установки и платящего), LTV на установку за 12 месяцев,
# LTV/CAC, срок окупаемости. Маржинальность — допущение: 50% выручки остаётся после
# роялти правообладателям и платёжных комиссий (параметр `MARGIN`).

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from streaming_analytics.analysis import CHANNEL_COLORS, q, record, save_fig, setup_style

setup_style()
MARGIN = 0.5
COHORTS = ("2024-01-01", "2025-05-01")  # у когорт есть 12+ месяцев истории

# %%
ue = q("""
    select channel, sum(installs) as installs, sum(trials) as trials, sum(payers) as payers,
           sum(spend_rub) as spend, sum(revenue_180d) as revenue_180d
    from marts.fct_channel_unit_economics
    where month between {a:Date} and {b:Date}
    group by channel
""", a=COHORTS[0], b=COHORTS[1]).set_index("channel")
ltv = q("""
    select channel, month_number, sum(revenue) as revenue
    from marts.fct_ltv where cohort_month between {a:Date} and {b:Date}
    group by channel, month_number order by channel, month_number
""", a=COHORTS[0], b=COHORTS[1])
ltv["cum"] = ltv.groupby("channel")["revenue"].cumsum()
ltv["ltv_margin"] = ltv["cum"] * MARGIN / ltv["channel"].map(ue["installs"])

ue["cac_install"] = ue["spend"] / ue["installs"]
ue["cac_payer"] = ue["spend"] / ue["payers"]
ue["pay_conversion"] = ue["payers"] / ue["installs"]
ue["ltv12_margin"] = ltv[ltv["month_number"] == 11].set_index("channel")["ltv_margin"]
ue["ltv_cac"] = ue["ltv12_margin"] / ue["cac_install"].replace(0, np.nan)


def payback(ch: str) -> float:
    g = ltv[(ltv["channel"] == ch) & (ltv["ltv_margin"] >= ue.loc[ch, "cac_install"])]
    return float(g["month_number"].min() + 1) if len(g) else np.nan


ue["payback_months"] = [payback(c) if ue.loc[c, "spend"] > 0 else 0 for c in ue.index]
cols = ["installs", "pay_conversion", "cac_install", "cac_payer", "ltv12_margin", "ltv_cac",
        "payback_months"]
ue[cols].sort_values("ltv_cac")

# %%
paid = ue[ue["spend"] > 0].sort_values("ltv_cac")
fig, ax = plt.subplots(figsize=(9, 3.5))
ax.barh(paid.index, paid["ltv_cac"], color=[CHANNEL_COLORS[c] for c in paid.index], height=0.6)
for i, v in enumerate(paid["ltv_cac"]):
    ax.text(v + 0.03, i, f"{v:.2f}", va="center", color="#191919")
ax.axvline(1, color="#666666", linestyle="--", linewidth=1)
ax.set_title("LTV (12 мес., маржинальный) / CAC по платным каналам")
save_fig(fig, "06_ltv_cac")

fig, ax = plt.subplots()
for c in paid.index:
    g = ltv[(ltv["channel"] == c) & (ltv["month_number"] <= 18)]
    ax.plot(g["month_number"] + 1, g["ltv_margin"], color=CHANNEL_COLORS[c], label=c)
    ax.axhline(ue.loc[c, "cac_install"], color=CHANNEL_COLORS[c], linestyle=":", linewidth=1)
ax.set_title("Окупаемость: маржинальный LTV на установку vs CAC (пунктир), ₽")
ax.set_xlabel("Месяцев с установки")
ax.legend(ncol=4)
save_fig(fig, "06_payback")

# %% [markdown]
# ## Сценарий: перераспределить бюджет `cpa_network`
# Переносим 50% бюджета худшего канала в лучший платный канал при сохранении его CAC
# (оптимистичное допущение: на практике CAC растёт с объёмом закупки).

# %%
worst, best = paid.index[0], paid.index[-1]
monthly_budget = ue.loc[worst, "spend"] / 17
moved = monthly_budget * 0.5
delta_margin = (moved / ue.loc[best, "cac_install"] * ue.loc[best, "ltv12_margin"]
                - moved / ue.loc[worst, "cac_install"] * ue.loc[worst, "ltv12_margin"])
print(f"Худший канал: {worst}, лучший: {best}. Перенос {moved:,.0f} ₽/мес. даёт "
      f"≈{delta_margin:,.0f} ₽ дополнительной маржи с каждой месячной когорты за 12 мес.")

# %%
record("unit_economics", margin_assumption=MARGIN, ltv_cac=ue["ltv_cac"].dropna().to_dict(),
       cac_install=ue["cac_install"].to_dict(), payback_months=ue["payback_months"].to_dict(),
       worst_channel=worst, best_channel=best, realloc_monthly_budget=moved,
       realloc_extra_margin_per_cohort=delta_margin);

# %% [markdown]
# ## Выводы
#
# * `cpa_network` — самый дешёвый канал по стоимости установки, но худший по возврату:
#   его пользователи быстрее уходят, и LTV/CAC ниже остальных платных каналов.
#   Это классическая ловушка оптимизации маркетинга по CPI.
# * **Рекомендация:** перевести оплату `cpa_network` с установок на платящих
#   (CPA за первую оплату) или сократить бюджет; освободившиеся деньги
#   направить в канал с лучшим LTV/CAC, проверяя рост CAC при масштабировании.
# * Маркетинг стоит оценивать по когортному LTV/CAC и сроку окупаемости, а не по CPI.
