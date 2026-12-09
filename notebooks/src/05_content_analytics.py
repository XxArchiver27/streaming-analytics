# %% [markdown]
# # 05. Контент-аналитика: жизненный цикл хитов и неанглоязычный контент
#
# Часть 1–4 — **реальные данные** Netflix Top 10 (2021–2026, 94 страны) с рейтингами IMDb.
# Часть 5 — как это проявляется у зрителей «Кадра».
#
# **Вопросы:** сколько живёт хит? Чем отличаются неанглоязычные тайтлы? Как хиты
# распространяются по странам и какие рынки похожи? Что предсказывает старт тайтла?

# %%
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from streaming_analytics.analysis import PALETTE, q, record, save_fig, setup_style

setup_style()

# %% [markdown]
# ## 1. Жизненный цикл: сколько недель тайтл держится в глобальном Top 10

# %%
life = q("""
    select title_key, any(content_type) as content_type, any(is_english) as is_english,
           count() as weeks_in_top10, max(hours_viewed) as peak_hours,
           argMax(week_number, hours_viewed) as peak_week,
           min(week) as debut
    from marts.fct_title_lifecycle group by title_key
""")
life = life[pd.to_datetime(life["debut"]) > pd.to_datetime(life["debut"]).min()]  # без «левой» цензуры
life["group"] = np.where(life["is_english"], "англоязычные", "неанглоязычные") + ", " + \
    life["content_type"].map({"tv": "сериалы", "movie": "фильмы"})
summary = life.groupby("group").agg(titles=("title_key", "size"),
                                    median_weeks=("weeks_in_top10", "median"),
                                    mean_weeks=("weeks_in_top10", "mean"),
                                    peak_in_debut_week=("peak_week", lambda s: (s == 0).mean()))
summary

# %%
curve = q("""
    select is_english, content_type, week_number, avg(share_of_peak) as share, count() as n
    from marts.fct_title_lifecycle where week_number <= 10
    group by is_english, content_type, week_number order by week_number
""")
fig, axes = plt.subplots(1, 2, figsize=(12, 4), sharey=True)
for ax, ct, title in zip(axes, ["tv", "movie"], ["Сериалы", "Фильмы"]):
    for i, (en, label) in enumerate([(True, "англоязычные"), (False, "неанглоязычные")]):
        g = curve[(curve["content_type"] == ct) & (curve["is_english"] == en)]
        ax.plot(g["week_number"], g["share"], label=label, color=PALETTE[i], marker="o",
                markersize=4)
    ax.set_title(f"{title}: доля от пиковой недели")
    ax.set_xlabel("Недель с дебюта")
axes[0].legend()
save_fig(fig, "05_lifecycle")

# %% [markdown]
# ## 2. Распространение по странам

# %%
diff = q("""
    select title_key, any(is_english) as is_english, count() as countries,
           median(lag_weeks) as median_lag
    from marts.fct_title_country where lag_weeks >= 0
    group by title_key
""")
spread = diff.groupby("is_english").agg(titles=("title_key", "size"),
                                        median_countries=("countries", "median"),
                                        median_lag_weeks=("median_lag", "median"))
spread

# %%
fig, ax = plt.subplots()
bins = np.arange(0, 96, 5)
for i, (en, label) in enumerate([(True, "англоязычные"), (False, "неанглоязычные")]):
    ax.hist(diff[diff["is_english"] == en]["countries"], bins=bins, alpha=0.6,
            label=label, color=PALETTE[i], density=True)
ax.set_title("В скольких странах тайтл попал в Top 10")
ax.set_xlabel("Число стран")
ax.legend()
save_fig(fig, "05_reach")

# %% [markdown]
# ## 3. Похожие рынки: кластеризация стран
# Признаки страны: доля локальных хитов (не попавших в глобальный Top 10), доля
# неанглоязычных и доля сериалов в её Top 10.

# %%
cty = q("""
    select c.country_name as country, c.country_iso2 as iso2,
           countIf(d.title_key = '') / count() as local_share,
           countIf(d.title_key != '' and not d.is_english) / countIf(d.title_key != '')
               as non_english_share,
           countIf(c.content_type = 'tv') / count() as tv_share
    from stg.stg_top10_countries as c
    left join stg.stg_dim_title as d on c.title_key = d.title_key
    group by country, iso2
""")
X = StandardScaler().fit_transform(cty[["local_share", "non_english_share", "tv_share"]])
scores = {k: silhouette_score(X, KMeans(k, n_init=20, random_state=0).fit_predict(X))
          for k in range(2, 8)}
k_best = max(scores, key=scores.get)
cty["cluster"] = KMeans(k_best, n_init=20, random_state=0).fit_predict(X)
print("silhouette:", {k: round(v, 3) for k, v in scores.items()}, "→ k =", k_best)
profile = cty.groupby("cluster")[["local_share", "non_english_share", "tv_share"]].mean()
profile["countries"] = cty.groupby("cluster")["country"].apply(
    lambda s: ", ".join(sorted(s)[:8]) + ("…" if len(s) > 8 else ""))
profile

# %%
fig, ax = plt.subplots(figsize=(9, 6))
for c, g in cty.groupby("cluster"):
    ax.scatter(g["local_share"], g["non_english_share"], s=40, color=PALETTE[c],
               label=f"кластер {c}", edgecolor="white", linewidth=1)
for _, r in cty.iterrows():
    if r["iso2"] in {"RU", "KR", "JP", "IN", "US", "GB", "BR", "MX", "TR", "DE", "FR", "TW"}:
        ax.annotate(r["iso2"], (r["local_share"], r["non_english_share"]), fontsize=8,
                    xytext=(3, 3), textcoords="offset points", color="#191919")
ax.set_xlabel("Доля локальных хитов в Top 10")
ax.set_ylabel("Доля неанглоязычных среди глобальных хитов")
ax.set_title("Кластеры рынков по вкусам аудитории")
ax.legend()
save_fig(fig, "05_country_clusters")

# %% [markdown]
# ## 4. Что предсказывает сильный старт
# Регрессия логарифма часов просмотра в неделю дебюта на характеристики тайтла
# (только сопоставленные с IMDb).

# %%
reg = q("""
    select l.title_key as title_key, l.hours_viewed as hours, l.is_english as is_english,
           l.content_type as content_type, d.average_rating as rating, d.num_votes as votes,
           toYear(l.week) as year, d.start_year as start_year
    from marts.fct_title_lifecycle as l
    inner join stg.stg_dim_title as d on l.title_key = d.title_key
    where l.week_number = 0 and d.tconst is not null and d.num_votes > 0
""")
reg = reg[reg["year"] > reg["year"].min()]
reg["log_hours"] = np.log(reg["hours"])
reg["log_votes"] = np.log(reg["votes"])
reg["library"] = (reg["year"] - reg["start_year"]) >= 2  # старый тайтл, добавленный в каталог
model = smf.ols("log_hours ~ is_english + C(content_type) + rating + log_votes + library"
                " + C(year)", data=reg).fit(cov_type="HC1")
print(model.summary().tables[1])
print(f"R² = {model.rsquared:.2f}, n = {int(model.nobs)}")

# %%
record("content", titles=len(life), weeks_summary=summary["median_weeks"].to_dict(),
       mean_weeks=summary["mean_weeks"].to_dict(),
       spread_countries=spread["median_countries"].to_dict(),
       spread_lag_weeks=spread["median_lag_weeks"].to_dict(),
       country_clusters=k_best, silhouette=scores[k_best],
       regression_r2=model.rsquared, coef_is_english=model.params["is_english[T.True]"],
       coef_log_votes=model.params["log_votes"], coef_rating=model.params["rating"],
       coef_library=model.params["library[T.True]"]);

# %% [markdown]
# ## 5. Зрители «Кадра», смотрящие неанглоязычный контент
# Связана ли доля неанглоязычных тайтлов в просмотрах с оттоком платящих?

# %%
v = q("""
    select * from marts.fct_viewer_content_retention
    where first_paid_ts < '2026-06-01' and views >= 5
""")
v["churned"] = v["churned"].astype(int)
v["non_en_heavy"] = v["non_english_share"] > v["non_english_share"].quantile(0.75)
logit = smf.logit("churned ~ non_english_share + np.log(views) + C(channel) + C(region)"
                  " + C(platform)", data=v).fit(disp=False)
or_non_en = float(np.exp(logit.params["non_english_share"] * 0.25))
churn_by_group = v.groupby("non_en_heavy")["churned"].mean()
print(f"Отток: топ-25% по неанглоязычному контенту {churn_by_group[True]:.1%}, "
      f"остальные {churn_by_group[False]:.1%}; OR на +25 п.п. доли = {or_non_en:.2f}, "
      f"p = {logit.pvalues['non_english_share']:.2g}")

# %%
record("content", kadr_churn_non_en_heavy=churn_by_group[True],
       kadr_churn_others=churn_by_group[False], kadr_non_en_or_per_25pp=or_non_en,
       kadr_non_en_p=logit.pvalues["non_english_share"]);

# %% [markdown]
# ## Выводы
#
# * **Хиты живут недолго.** Медианный тайтл держится в глобальном Top 10 две недели,
#   у 60–70% тайтлов пик приходится на неделю дебюта. Окно для промо — первые 1–2 недели.
#   Неанглоязычные сериалы — исключение: медиана 3 недели и чаще поздний пик, они
#   «разгораются» за счёт сарафанного радио.
# * **Неанглоязычные хиты локальнее.** Медианный англоязычный тайтл попадает в Top 10
#   41 страны, неанглоязычный — 16. Netflix выпускает тайтлы глобально, поэтому в странах
#   они появляются в Top 10 сразу (медианный лаг — 0 недель).
# * **Два типа рынков.** Азиатские рынки (Япония, Корея, Индонезия и др.) отличаются
#   высокой долей локальных хитов и неанглоязычного контента; остальной мир смотрит
#   преимущественно глобальный англоязычный каталог. Для первых важны локальные права.
# * **Что предсказывает сильный старт** (R² ≈ 0.42): известность тайтла (голоса IMDb),
#   англоязычность и то, что это новинка: библиотечные тайтлы стартуют примерно вдвое слабее.
#   Рейтинг IMDb при прочих равных не помогает: зрители выбирают громкое, а не лучшее.
# * **В «Кадре»** зрители неанглоязычного контента уходят реже: +25 п.п. доли таких
#   просмотров снижают шансы оттока примерно на 23% с поправкой на канал, регион и
#   активность. **Рекомендация:** расширять каталог корейских, испанских и турецких
#   сериалов и продвигать их в рекомендациях как инструмент удержания.
