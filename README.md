# Аналитика онлайн-кинотеатра: продукт, эксперименты и контент

[![CI](https://github.com/AnastasiaJordanidi27/streaming-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/AnastasiaJordanidi27/streaming-analytics/actions/workflows/ci.yml)

Сквозной проект продуктового аналитика на двух слоях данных:

* **реальные данные** о просмотрах Netflix (Top 10 за 284 недели, 94 страны, 3 631 тайтл),
  сопоставленные с IMDb;
* **смоделированный онлайн-кинотеатр «Кадр»**: 150 тыс. пользователей, 5 млн событий,
  подписки, платежи и маркетинг за 2024–2026 годы. Зрители «Кадра» смотрят тайтлы
  с реальной недельной популярностью Netflix.

Путь от сырых событий до решений: хранилище в ClickHouse → модели dbt с тестами качества →
оркестрация Airflow → A/B-тест, квазиэксперимент, когорты, юнит-экономика → дашборд →
аналитическая записка с рекомендациями.

> Проект независимый и не связан с Netflix или IMDb. «Кадр» — вымышленный сервис.

## Ключевые результаты

| Вопрос | Метод | Результат |
|---|---|---|
| Работает ли новый онбординг? | A/B-тест: SRM, z-тест, CUPED, bootstrap, дельта-метод, Холм | Конверсия в триал **+3,0 п.п.** (95% ДИ 1,3…4,6; p < 0,001), оплаты **+2,1 п.п.** Рекомендация: раскатить, следить за вовлечённостью |
| Окупилось ли повышение цен на 20%? | Difference-in-differences, event study | Месячный отток **+3,0 п.п. (+32%)**, платящих **−15%**, выручка лишь **+1,4%**. Рекомендация: не распространять на другие регионы |
| Какой канал привлечения хуже всех? | Когорты, логит оттока, LTV/CAC | `cpa_network`: самая дешёвая установка, но шансы оттока **в 1,8 раза выше** и худший LTV/CAC (**1,05** против 1,57 у лучшего канала) |
| Кого удерживает контент? | Логистическая регрессия | +25 п.п. неанглоязычного контента в просмотрах → шансы оттока **−20%** |
| Как живут хиты Netflix? | Жизненный цикл, кластеризация, регрессия | Медианный хит держится в Top 10 **2 недели**; неанглоязычные хиты попадают в Top 10 **16 стран** против **41** у англоязычных |
| Можно ли доверять данным? | Тесты dbt, мониторинг метрик | Найдены дубли событий, день без логов Android и баг плеера в версии 5.4.0 (**−39%** запусков за неделю) |

Подробно — в [аналитической записке](docs/memo.md).

![Эффект нового онбординга](reports/figures/03_ab_effects.png)

## Стек и что он показывает

| Требование вакансий | Где в проекте |
|---|---|
| SQL: оконные функции, CTE, сложные JOIN | [dbt/models](dbt/models): когорты, LTV с накопительной суммой, event study в ClickHouse |
| ClickHouse | [sql/ddl/raw.sql](sql/ddl/raw.sql): MergeTree, партиционирование, ключи сортировки; 5,7 млн строк |
| dbt | staging → intermediate → marts, 36 тестов данных, включая собственные проверки качества |
| Python: pandas, numpy, scipy, statsmodels, scikit-learn | [notebooks](notebooks), [src/streaming_analytics](src/streaming_analytics) |
| A/B-тесты и статистика | собственная библиотека [abkit](src/streaming_analytics/abkit) с юнит-тестами |
| Продуктовые метрики | DAU/MAU, воронка, retention, LTV, ARPPU, CAC, ROAS, payback — [словарь метрик](docs/metrics.md) |
| Airflow | [airflow/dags](airflow/dags): ежедневная загрузка и еженедельное обновление контента |
| BI | Superset в Docker и инструкция для DataLens — [docs/dashboards.md](docs/dashboards.md) |
| Docker, Git, CI | [docker-compose.yml](docker-compose.yml), [GitHub Actions](.github/workflows/ci.yml): линтеры, тесты, сквозной прогон на ClickHouse |
| Качество кода | ruff, sqlfluff, pytest (41 тест) |

## Архитектура

```mermaid
flowchart LR
    subgraph sources[Источники]
        NF[Netflix Top 10<br/>TSV]
        IMDB[IMDb datasets]
        GEN[Генератор «Кадра»<br/>события, подписки, платежи]
    end
    subgraph python[Python]
        ING[ingestion<br/>парсинг и сопоставление тайтлов]
        LOAD[loader<br/>идемпотентная загрузка]
    end
    subgraph ch[ClickHouse]
        RAW[(raw)] --> STG[(stg)] --> INT[(int)] --> MARTS[(marts)]
    end
    NF --> ING
    IMDB --> ING
    ING --> GEN
    ING --> LOAD
    GEN --> LOAD --> RAW
    MARTS --> NB[Ноутбуки:<br/>A/B, DiD, когорты, контент]
    MARTS --> BI[Superset / DataLens]
    NB --> MEMO[Записка и findings.json]
    AF[Airflow] -.оркестрация.-> LOAD
    AF -.-> STG
```

Модели dbt строятся слоями: `stg_*` очищают данные (дедупликация событий, часовой пояс
Europe/Moscow), `int_*` собирают выручку пользователя и недели тайтлов, `fct_*` отвечают
на конкретные вопросы.

## Что реально, что смоделировано

| Данные | Источник | Как используются |
|---|---|---|
| Netflix Top 10: глобальный и по странам, 2021–2026 | [top10.netflix.com](https://top10.netflix.com), публичные TSV | Анализ жизненного цикла хитов, рынков, популярности; недельная популярность тайтлов в «Кадре» |
| IMDb: тайтлы и рейтинги | [IMDb Non-Commercial Datasets](https://developer.imdb.com/non-commercial-datasets/) | Жанры, год, рейтинг и известность тайтла; сопоставлено 82% тайтлов Netflix |
| Пользователи, события, подписки, платежи, маркетинг «Кадра» | [генератор](src/streaming_analytics/generator) с фиксированным seed | Продуктовая аналитика, A/B-тест, квазиэксперимент, юнит-экономика |

**Как проверяется анализ смоделированных данных.** В генератор заложены эффекты
([generator/effects.yaml](generator/effects.yaml)): результат эксперимента, повышение цен,
слабый канал, сбои логирования, баг релиза. Ноутбуки этот файл не читают и ищут эффекты
вслепую, как в реальных данных. Затем [tests/test_findings.py](tests/test_findings.py)
сверяет найденное с заложенным: регионы и дату повышения цен, попадание истинного эффекта
в доверительный интервал, даты инцидентов. Так проверяется корректность методов, а не
только работоспособность кода.

Сырые данные Netflix и IMDb в репозиторий не входят: скачайте их по инструкции ниже.

## Быстрый старт

Нужны Python 3.11+ и [uv](https://docs.astral.sh/uv/). ClickHouse — локальный бинарник или
Docker.

```bash
make setup                 # зависимости
make ingest                # Netflix + IMDb → data/content (IMDb скачивается автоматически)
make generate             # «Кадр»: 150 тыс. пользователей (MODE=demo — 20 тыс.)
make clickhouse            # локальный ClickHouse в отдельном терминале (или make up)
make load                 # parquet → ClickHouse raw
make dbt                   # модели и тесты dbt
make notebooks             # выполнить ноутбуки и сверить выводы с заложенными эффектами
```

Файлы Netflix (`all-weeks-global.tsv`, `all-weeks-countries.tsv`, `most-popular.tsv`)
скачиваются вручную с [top10.netflix.com](https://top10.netflix.com) в `data/raw/netflix/`.
Без них генератор строит популярность тайтлов по IMDb, но ноутбук 05 требует данных Netflix.

Полный стенд в Docker — ClickHouse, Airflow (http://localhost:8080) и Superset
(http://localhost:8088):

```bash
make up
```

## Ноутбуки

| Ноутбук | Вопрос |
|---|---|
| [01 Обзор и качество данных](notebooks/01_overview_data_quality.ipynb) | Как растёт сервис и можно ли доверять событиям? |
| [02 Воронка, удержание, LTV](notebooks/02_funnel_retention_ltv.ipynb) | Где теряются пользователи и чем различаются каналы? |
| [03 A/B-тест онбординга](notebooks/03_ab_test_onboarding.ipynb) | Раскатывать ли новый онбординг? |
| [04 Повышение цен (DiD)](notebooks/04_price_increase_did.ipynb) | Окупилось ли повышение цен? |
| [05 Контент-аналитика](notebooks/05_content_analytics.ipynb) | Как живут хиты и кого удерживает контент? |
| [06 Юнит-экономика](notebooks/06_unit_economics.ipynb) | Куда перераспределить маркетинговый бюджет? |

Исходники ноутбуков — в [notebooks/src](notebooks/src) (формат py:percent, удобный для
ревью). `make notebooks` собирает из них `.ipynb` и выполняет.

## Структура

```text
├── airflow/dags/           DAG-и: kadr_daily, netflix_weekly
├── config/settings.yaml    seed, период, режимы demo/full, ClickHouse
├── dbt/                    staging → intermediate → marts, тесты качества
├── docs/                   записка, словарь метрик, источники, дашборды
├── generator/              параметры и заложенные эффекты «Кадра»
├── notebooks/              анализ (src/ — исходники)
├── reports/                графики и findings.json
├── sql/ddl/                схема raw-слоя ClickHouse
├── src/streaming_analytics/
│   ├── abkit/              A/B-тесты: дизайн, тесты, CUPED, DiD
│   ├── generator/          симуляция «Кадра»
│   ├── ingestion/          Netflix, IMDb, сопоставление тайтлов
│   └── loader.py           загрузка в ClickHouse
└── tests/                  pytest: модули, интеграция с ClickHouse, сверка выводов
```

## Ограничения

* Данные «Кадра» смоделированы. Они проверяют методы анализа, но не отражают реальный рынок.
* В Netflix Top 10 есть только тайтлы, попавшие в десятку; хвост каталога не виден.
* Сопоставление с IMDb — по названию, типу и году; 18% тайтлов (в основном шоу и
  локальные названия) остались без пары.
* Маржинальность в юнит-экономике — допущение (50%), вынесенное в параметр.
* Стенд Docker описан, но в CI проверяется сквозной прогон без Docker Compose.

## Лицензия

Код — [MIT](LICENSE). Данные Netflix и IMDb распространяются на условиях их владельцев и
в репозиторий не входят. Information courtesy of IMDb (https://www.imdb.com). Used with
permission.
