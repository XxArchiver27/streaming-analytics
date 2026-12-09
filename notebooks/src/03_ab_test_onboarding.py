# %% [markdown]
# # 03. A/B-тест нового онбординга
#
# **Контекст.** Команда продукта переделала онбординг: короче, с подбором жанров и
# предложением триала на последнем экране. Новые установки делились 50/50 по `user_id`.
#
# **Гипотеза.** Новый онбординг увеличивает конверсию установки в старт триала.
#
# | Метрика | Тип | Тест |
# |---|---|---|
# | Конверсия в триал | основная | z-тест долей, CUPED |
# | Конверсия в оплату | вторичная | z-тест долей |
# | Выручка 30 дней на пользователя | вторичная | Welch + bootstrap |
# | Доля запусков плеера из карточки | guardrail, ratio-метрика | дельта-метод |
#
# Уровень значимости 5%, мощность 80%, поправка Холма на вторичные метрики.

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from streaming_analytics.abkit import (
    bootstrap_diff, cuped, delta_method_ratio, holm, mde_proportion, sample_size_proportion,
    srm_check, welch_ttest, ztest_proportions,
)
from streaming_analytics.analysis import PALETTE, q, record, save_fig, setup_style

setup_style()

# %% [markdown]
# ## 1. Дизайн: сколько нужно пользователей
# Базовая конверсия в триал берётся из периода до теста.

# %%
base = q("""
    select avg(trial_start) as p from marts.fct_funnel
    where install_date between '2024-12-01' and '2025-02-28'
""")["p"].iat[0]
n_needed = sample_size_proportion(base, 0.03)
weekly_installs = q("""
    select count() / 13 as n from marts.fct_funnel
    where install_date between '2024-12-01' and '2025-02-28'
""")["n"].iat[0]
print(f"База {base:.1%}; на группу для MDE 3 п.п. нужно {n_needed:,} пользователей; "
      f"≈{2 * n_needed / weekly_installs:.1f} недели трафика")

# %%
users = q("select * from marts.fct_experiment_users")
users["variant"].value_counts()

# %% [markdown]
# ## 2. Проверка сплита (SRM)

# %%
n_c, n_t = (users["variant"] == "control").sum(), (users["variant"] == "treatment").sum()
srm = srm_check(n_c, n_t)
print(srm)
mde_actual = mde_proportion(base, min(n_c, n_t))
print(f"Фактический MDE при этих объёмах: {mde_actual:.2%}")

# %% [markdown]
# ## 3. Основная метрика — конверсия в триал

# %%
c, t = users[users["variant"] == "control"], users[users["variant"] == "treatment"]
primary = ztest_proportions(c["trial_start"].sum(), len(c), t["trial_start"].sum(), len(t))
print(f"control {c['trial_start'].mean():.2%}  treatment {t['trial_start'].mean():.2%}")
primary

# %% [markdown]
# ### CUPED
# Ковариата — число визитов на лендинг до установки: известна до рандомизации, коррелирует
# с вовлечённостью. Сужает доверительный интервал без смещения оценки.

# %%
y = users["trial_start"].astype(float).to_numpy()
x = users["pre_install_visits"].astype(float).to_numpy()
y_cuped = cuped(y, x)
is_t = (users["variant"] == "treatment").to_numpy()
primary_cuped = welch_ttest(y_cuped[~is_t], y_cuped[is_t])
var_reduction = 1 - np.var(y_cuped) / np.var(y)
print(f"corr(y, x) = {np.corrcoef(y, x)[0, 1]:.3f}; дисперсия снизилась на {var_reduction:.1%}")
primary_cuped

# %% [markdown]
# ## 4. Вторичные метрики и guardrail

# %%
paid = ztest_proportions(c["paid"].sum(), len(c), t["paid"].sum(), len(t))
rev_w = welch_ttest(c["revenue_30d"], t["revenue_30d"])
rev_b = bootstrap_diff(c["revenue_30d"].to_numpy(), t["revenue_30d"].to_numpy(), n_boot=5000)

plays = q("""
    select e.user_id as user_id,
           countIf(e.event_name = 'play') as plays,
           countIf(e.event_name = 'title_view') as title_views
    from stg.stg_app_events as e
    inner join marts.fct_experiment_users as x on e.user_id = x.user_id
    where e.event_name in ('play', 'title_view')
      and e.event_ts < x.assigned_ts + toIntervalDay(30)
    group by e.user_id having title_views > 0
""").merge(users[["user_id", "variant"]], on="user_id")
pc, pt = plays[plays["variant"] == "control"], plays[plays["variant"] == "treatment"]
guard = delta_method_ratio(pc["plays"], pc["title_views"], pt["plays"], pt["title_views"])

secondary = pd.DataFrame(
    [paid, rev_w, rev_b, guard],
    index=["paid_conversion", "revenue_30d (Welch)", "revenue_30d (bootstrap)",
           "play_rate (delta)"])
secondary["p_holm"] = holm(secondary["p_value"].tolist())
secondary

# %%
fig, ax = plt.subplots(figsize=(9, 3))
rows = [("Триал, п.п.", primary, 100), ("Триал + CUPED, п.п.", primary_cuped, 100),
        ("Оплата, п.п.", paid, 100)]
for i, (name, r, k) in enumerate(rows):
    ax.plot([r.ci_low * k, r.ci_high * k], [i, i], color=PALETTE[0], linewidth=3)
    ax.plot(r.effect * k, i, "o", color=PALETTE[0], markersize=8)
ax.axvline(0, color="#666666", linewidth=1)
ax.set_yticks(range(len(rows)), [r[0] for r in rows])
ax.set_title("Эффект нового онбординга: оценка и 95% ДИ")
save_fig(fig, "03_ab_effects")

# %%
record("experiment", baseline_trial=base, n_control=n_c, n_treatment=n_t,
       srm_p=srm.p_value, srm=srm.is_srm, sample_size_per_group=n_needed, mde=mde_actual,
       trial_effect=primary.effect, trial_ci=[primary.ci_low, primary.ci_high],
       trial_p=primary.p_value, trial_effect_cuped=primary_cuped.effect,
       trial_ci_cuped=[primary_cuped.ci_low, primary_cuped.ci_high],
       cuped_variance_reduction=var_reduction,
       paid_effect=paid.effect, paid_p_holm=secondary.loc["paid_conversion", "p_holm"],
       revenue_30d_effect=rev_w.effect,
       guardrail_play_rate_p=guard.p_value)

# %% [markdown]
# ## Решение
#
# * Сплит корректный (SRM не обнаружен).
# * CUPED почти не сузил интервал: у бинарной метрики слабая связь с визитами до установки
#   (дисперсия снизилась лишь на несколько процентов). Выигрыш от CUPED равен квадрату
#   корреляции с ковариатой, поэтому для конверсий лучше искать более сильный предиктор.
# * Новый онбординг увеличивает конверсию в триал примерно на 3 п.п. (≈ +12% относительно
#   базы); эффект значим, интервал не включает ноль.
# * Конверсия в оплату (+2 п.п.) и выручка 30 дней на пользователя растут вслед за триалами,
#   значимо и после поправки Холма.
# * Guardrail-метрика (доля открытий карточки с запуском плеера) снизилась примерно на 1 п.п.
#   (p ≈ 0.03). Вероятное объяснение — состав аудитории: онбординг доводит до триала менее
#   вовлечённых пользователей. Это стоит проверить срезом по активности до установки.
# * **Рекомендация:** раскатить новый онбординг на 100%: выигрыш в оплатах перевешивает
#   небольшое снижение вовлечённости. Параллельно отслеживать конверсию триал → оплата и долю
#   запусков плеера у новых когорт.
