# Streaming Analytics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Портфолио-проект «Контент и подписчики онлайн-кинотеатра»: реальные данные Netflix Top 10 + IMDb и смоделированный кинотеатр «Кадр» → ClickHouse → dbt-витрины → анализ (продукт, контент, эксперименты, мониторинг) → дашборд и аналитическая записка.

**Architecture:** Python-пакет `streaming_analytics` (ingestion, generator, abkit, loader) пишет parquet в `data/`, загрузчик кладёт его в ClickHouse (raw), dbt строит staging/intermediate/marts, ноутбуки читают витрины через `clickhouse-connect`. Airflow и Superset описаны в Docker Compose для запуска у пользователя.

**Tech Stack:** Python 3.11 (uv), pandas, numpy, scipy, statsmodels, scikit-learn, pyarrow, clickhouse-connect, dbt-core + dbt-clickhouse, ClickHouse 26.x, Airflow 2.x, Superset, pytest, ruff, sqlfluff, GitHub Actions, matplotlib/plotly, nbconvert.

**Spec:** `docs/design.md`

## Global Constraints
- Python ≥ 3.11; управление окружением через `uv`; зависимости в `pyproject.toml`.
- README и записка — на русском; код, таблицы, колонки — на английском, snake_case.
- Вымышленный сервис называется «Кадр» (`kadr`); цены в рублях; период 2024-01-01 — 2026-11-30.
- Генератор детерминирован: `seed` в конфиге, одинаковый seed → идентичные файлы.
- Два режима объёма: `demo` (≈20 000 пользователей) и `full` (≈150 000).
- Сырые файлы Netflix/IMDb и сгенерированные данные не коммитятся; в репозитории только маленькие фикстуры для тестов/CI.
- Никаких логотипов Netflix; в README пометка «независимый аналитический проект».
- Раздел README «Что реально, что смоделировано» обязателен.
- Заложенные эффекты описаны в `generator/effects.yaml`; ноутбуки не читают этот файл.

## Review Focus
1. Названия Netflix с суффиксами сезонов («Title: Season 2», «Limited Series») и не-латиница — сопоставление с IMDb не должно падать; несопоставленные сохраняются с флагом, доля сопоставления считается.
2. Изменение схемы/пропуск недели в TSV Netflix — парсер валидирует колонки и падает с понятным сообщением; dbt-тест ловит дыры в неделях.
3. Пустая группа или нулевая дисперсия в abkit — функции возвращают понятную ошибку, а не NaN молча.
4. Границы недель/часовые пояса: недели Netflix — пн–вс; события «Кадра» в UTC, витрины — по Москве (Europe/Moscow).
5. Повторный запуск загрузчика не дублирует данные (идемпотентная перезапись партиций).

---

### Task 1: Каркас репозитория и окружение
**Files:** Create `pyproject.toml`, `Makefile`, `.gitignore`, `.pre-commit-config.yaml`, `ruff.toml`, `.sqlfluff`, `src/streaming_analytics/__init__.py`, `tests/test_smoke.py`, `config/settings.yaml`.
**Interfaces:** Produces `streaming_analytics.config.load_settings(path="config/settings.yaml") -> dict` (ключи: `seed`, `mode`, `start_date`, `end_date`, `n_users` по режимам, `clickhouse` host/port/db).
- [ ] Test `test_load_settings_has_modes`: `s["n_users"]["demo"] == 20000` и `s["n_users"]["full"] == 150000`, `s["start_date"] == "2024-01-01"`.
- [ ] Implement, `uv sync`, `uv run pytest` → PASS; `git init`, commit.
- [ ] Make-цели: `setup`, `test`, `lint`, `ingest`, `generate`, `load`, `dbt`, `notebooks`, `demo` (всё подряд в demo-режиме), `up` (docker compose).

### Task 2: Загрузка реальных данных (Netflix Top 10, IMDb)
**Files:** `src/streaming_analytics/ingestion/{netflix.py,imdb.py,matching.py}`, `tests/fixtures/{all_weeks_global_sample.tsv,all_weeks_countries_sample.tsv,imdb_basics_sample.tsv,imdb_ratings_sample.tsv}`, `tests/test_ingestion.py`.
**Interfaces:** Produces
- `read_top10_global(path) -> pd.DataFrame` колонки `week:date, category:str, weekly_rank:int, show_title:str, season_title:str|None, weekly_hours_viewed:float, weekly_views:float|None, runtime:float|None, cumulative_weeks_in_top_10:int, is_english:bool, content_type:{'movie','tv'}`.
- `read_top10_countries(path) -> pd.DataFrame` колонки `country_iso2, country_name, week, category, weekly_rank, show_title, season_title, cumulative_weeks_in_top_10, is_english, content_type`.
- `read_engagement_reports(dir) -> pd.DataFrame` (опционально, если в `data/raw/netflix/engagement/` лежат Excel «What We Watched»): `period, title, available_globally, release_date, hours_viewed, views, runtime`; без файлов возвращает пустой DataFrame, а блок B использует только Top 10.
- `download_imdb(dest_dir) -> list[Path]`; `read_imdb(dest_dir) -> pd.DataFrame` (`tconst, title_type, primary_title, start_year, runtime_minutes, genres:list[str], average_rating, num_votes`), фильтр title_type ∈ {movie, tvSeries, tvMiniSeries, tvMovie}.
- `normalize_title(s) -> str`; `match_titles(netflix_df, imdb_df) -> pd.DataFrame` (+ `tconst`, `match_method ∈ {exact_year, exact, none}`), выбор при нескольких кандидатах — максимум `num_votes`.
- `build_content(raw_dir, out_dir) -> dict` — пишет `top10_global.parquet`, `top10_countries.parquet`, `dim_title.parquet`, возвращает `{"match_rate": float, "weeks": int}`.
- [ ] Tests: парсинг фикстур даёт ожидаемые колонки и типы; `normalize_title("Stranger Things: Season 4") == "stranger things"`; «Squid Game»/«Игра в кальмара»-подобный не-латинский заголовок не падает; отсутствующая колонка → `ValueError` с именем колонки; `match_rate` на фикстуре == ожидаемому значению.
- [ ] Фактическую схему колонок TSV взять из реального файла (первая строка) и зафиксировать в фикстуре.
- [ ] Implement → PASS → commit.

### Task 3: Генератор «Кадра»
**Files:** `src/streaming_analytics/generator/{config.py,users.py,subscriptions.py,views.py,events.py,marketing.py,run.py}`, `generator/params.yaml`, `generator/effects.yaml`, `tests/test_generator.py`.
**Interfaces:** Consumes `top10_global.parquet`, `dim_title.parquet`. Produces `generate(settings: dict, content_dir: Path, out_dir: Path) -> dict[str, int]` (число строк по таблицам) и parquet-таблицы:
`users(user_id, install_ts, platform, region, channel, os_version, app_version)`,
`app_events(event_id, user_id, event_ts, event_name, platform, app_version, screen)` — event_name ∈ {install, onboarding_view, onboarding_complete, registration, trial_start, search, title_view, play},
`subscriptions(sub_id, user_id, plan, price_rub, start_ts, end_ts, is_trial, status, cancel_reason)`,
`payments(payment_id, user_id, sub_id, paid_ts, amount_rub, is_refund)`,
`views(view_id, user_id, title_key, started_ts, minutes_watched, device)`,
`marketing_spend(date, channel, spend_rub, impressions, clicks)`,
`experiment_assignments(user_id, experiment_id, variant, assigned_ts)`.
- Параметры (`params.yaml`): тарифы и цены (₽), trial 7 дней, базовые конверсии воронки, базовый месячный отток, CAC по каналам; в README — источники значений.
- Эффекты (`effects.yaml`): (1) `onboarding_v2` +3 п.п. к конверсии в trial, 50/50, 2025-03-03…2025-04-13; (2) повышение цены +20 % в регионах группы A с 2025-09-01; (3) канал `cpa_network` дешёвый с удержанием ниже на 30 %; (4) зрители неангл. контента — отток ниже на 15 %; (5) дубли 2 % событий `app_events` 2025-06-10 и отсутствие событий Android 2025-11-02; (6) Android 2026-02-16…2026-02-22 — падение `play` на 40 % для app_version 5.4.0.
- Просмотры: тайтл недели сэмплируется пропорционально реальным `weekly_hours_viewed`; неделя выхода тайтла в топ-1 глобально → ×1.5 к установкам на 7 дней.
- [ ] Tests: одинаковый seed → одинаковый хеш файлов; в demo ≈20 000 пользователей (±1 %); воронка монотонна (оплативших ≤ trial ≤ регистраций ≤ установок); у каждого платежа есть подписка; доля групп эксперимента 50 ± 1 %; повышение цены видно только в регионах A и только после даты.
- [ ] Implement → PASS → commit.

### Task 4: abkit — статистика экспериментов
**Files:** `src/streaming_analytics/abkit/{design.py,tests.py,variance.py,quasi.py}`, `tests/test_abkit.py`.
**Interfaces:** Produces
- `sample_size_proportion(p_base, mde_abs, alpha=0.05, power=0.8, ratio=1.0) -> int` (на группу), `mde_proportion(p_base, n_per_group, alpha=0.05, power=0.8) -> float`.
- `srm_check(n_control, n_treatment, expected_ratio=0.5) -> SRMResult(chi2, p_value, is_srm)` (порог p < 0.001).
- `ztest_proportions(x_c, n_c, x_t, n_t) -> TestResult(effect, ci_low, ci_high, p_value)`; `welch_ttest(a, b) -> TestResult`.
- `cuped(y, x) -> np.ndarray` (θ = cov(y,x)/var(x)).
- `bootstrap_diff(a, b, stat=np.mean, n_boot=10_000, seed=0) -> TestResult`.
- `delta_method_ratio(num_c, den_c, num_t, den_t) -> TestResult`.
- `holm(p_values: list[float]) -> list[float]`.
- `did(df, outcome, treated_col, post_col, cluster_col=None) -> TestResult` (statsmodels OLS с взаимодействием, кластерные ошибки).
- [ ] Tests: `sample_size_proportion(0.10, 0.01) ` в пределах ±1 % от 14 750 (statsmodels NormalIndPower как эталон); SRM 5000/5200 → `is_srm False`, 5000/5600 → True; CUPED снижает дисперсию при corr=0.7 примерно на 49 %; bootstrap и Welch на одних данных дают близкие CI; DiD на синтетике с эффектом 2.0 возвращает 2.0 ± 0.2; пустой массив → `ValueError`; нулевая дисперсия ковариаты в CUPED → `ValueError`.
- [ ] Implement → PASS → commit.

### Task 5: ClickHouse — схема и загрузка
**Files:** `sql/ddl/raw.sql`, `src/streaming_analytics/loader.py`, `scripts/clickhouse_local.sh` (запуск локального сервера без Docker), `tests/test_loader.py` (маркер `clickhouse`, пропускается без сервера).
**Interfaces:** Produces `load_parquet_dir(dir: Path, database="raw") -> dict[str,int]`; таблицы `raw.*` — MergeTree, `PARTITION BY toYYYYMM(<ts>)`, `ORDER BY` по (user_id, ts) для событий и (week, category, weekly_rank) для Netflix. Перезагрузка: `TRUNCATE` + insert (идемпотентно).
- [ ] Test: двойная загрузка фикстуры → число строк не удваивается.
- [ ] Implement → PASS → commit.

### Task 6: dbt-проект
**Files:** `dbt/dbt_project.yml`, `dbt/profiles.yml` (env vars), `dbt/models/staging/*`, `dbt/models/intermediate/*`, `dbt/models/marts/*`, `dbt/tests/*.sql`, `dbt/models/**/schema.yml`.
**Interfaces:** Marts (база `marts`):
`fct_daily_activity(date, platform, dau, new_users, plays)`, `fct_funnel(cohort_week, channel, platform, installs, registrations, trials, paid)`,
`fct_subscription_retention(cohort_month, months_since_start, active_subs, retention)`,
`fct_ltv(cohort_month, channel, users, revenue_rub, ltv_rub_90d, ltv_rub_365d)`,
`fct_channel_unit_economics(month, channel, spend_rub, new_paid, cac_rub, ltv_365_rub, ltv_cac, payback_months)`,
`fct_experiment_users(user_id, experiment_id, variant, converted_trial, revenue_30d, pre_period_sessions)`,
`fct_title_lifecycle(title_key, content_type, is_english, first_week, weeks_in_top10, peak_rank, hours_week1, hours_total, half_life_weeks)`,
`fct_title_country(title_key, country_iso2, first_week_in_country, weeks_in_top10)`,
`dim_title(title_key, show_title, tconst, genres, average_rating, num_votes, start_year, match_method)`,
`fct_viewer_content_retention(user_id, primary_language_segment, top_title_key, retained_m3)`.
Staging дедуплицирует `app_events` по `event_id`; время приводится к Europe/Moscow.
- [ ] Тесты: unique/not_null ключей, relationships payments→subscriptions, accepted_values по event_name/plan/channel; кастомные: `assert_no_missing_weeks_netflix`, `assert_no_missing_days_events` (ожидаемо ловит инцидент 2025-11-02 → severity warn), `assert_match_rate_above_threshold` (≥ 0.7, warn).
- [ ] `dbt build` в demo-режиме → все error-тесты PASS → commit.

### Task 7: Аналитические ноутбуки
**Files:** `notebooks/01_data_quality.ipynb`, `02_product_metrics.ipynb`, `03_content_netflix.ipynb`, `04_ab_test_onboarding.ipynb`, `05_price_increase_did.ipynb`, `06_monitoring_root_cause.ipynb`, `src/streaming_analytics/viz.py` (единый стиль графиков), `reports/figures/*.png`.
**Interfaces:** Consumes marts через `clickhouse_connect`, abkit.
- Каждый ноутбук: вопрос → данные → метод → результат → вывод/рекомендация; в конце блок «Что это значит для бизнеса».
- 04: дизайн (MDE, размер выборки) → SRM → z-test → CUPED → бутстрап ARPU → дельта-метод (просмотры на пользователя) → Holm.
- 05: параллельные тренды (график + тест на пред-периоде) → DiD с кластерными ошибками → проверка устойчивости (плацебо-дата).
- 06: аномалия в `dau`/`plays` → декомпозиция по платформе/версии → вывод «баг 5.4.0» + отдельно инциденты данных.
- 03: жизненный цикл, кластеры стран (k-means по векторам доли жанров/языков), регрессия log(hours_week1) на характеристики.
- [ ] `make notebooks` (nbconvert --execute) отрабатывает без ошибок; все найденные эффекты сверяются с `effects.yaml` в отдельном тесте `tests/test_findings.py` (сравнение итоговых чисел из `reports/findings.json` с заложенными, допуск задан).
- [ ] Commit.

### Task 8: Оркестрация, BI, CI
**Files:** `docker-compose.yml` (clickhouse, airflow-standalone, superset), `airflow/dags/{netflix_top10_weekly.py,kadr_daily.py}`, `dashboards/superset/` (экспорт датасетов/чартов, SQL чартов), `dashboards/datalens.md`, `.github/workflows/ci.yml`, `tests/test_dags.py`.
- DAG `netflix_top10_weekly`: по понедельникам — скачать TSV (при 403 — задача ждёт файл в `data/raw/netflix/`, сенсор), `build_content`, загрузка, `dbt build --select +tag:content`.
- DAG `kadr_daily`: генерация дня → загрузка → `dbt build`.
- CI: ruff, sqlfluff lint, pytest (без ClickHouse), затем job с сервис-контейнером ClickHouse: загрузка фикстур + `dbt build`.
- [ ] `tests/test_dags.py`: DAG-файлы импортируются (DagBag без ошибок) — запускается, если установлен Airflow (иначе skip).
- [ ] Docker здесь недоступен: compose/Superset проверяются пользователем; в README честно указано.
- [ ] Commit.

### Task 9: Витрина проекта — README и аналитическая записка
**Files:** `README.md`, `reports/analytical_memo.md`, `docs/metrics_dictionary.md`, `docs/data_sources.md`, `LICENSE`.
- README: бизнес-вопрос → 5 ключевых находок с цифрами → скриншоты/графики → архитектура → стек → как запустить (`make demo`) → «Что реально, что смоделировано» → источники данных и условия использования (IMDb non-commercial, Netflix — публичные выгрузки, проект неофициальный).
- Записка 3–5 страниц: находки в цифрах и рекомендации с оценкой эффекта в рублях.
- [ ] Все числа в README/записке совпадают с `reports/findings.json`.
- [ ] Commit.
