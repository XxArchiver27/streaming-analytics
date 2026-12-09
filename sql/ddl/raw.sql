-- Raw layer: data as it arrives (Netflix/IMDb exports and «Кадр» event logs).
-- MergeTree tables partitioned by month; ORDER BY chosen for the typical access path.

CREATE DATABASE IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.netflix_top10_global
(
    week                        Date,
    category                    LowCardinality(String),
    weekly_rank                 UInt8,
    show_title                  String,
    season_title                Nullable(String),
    weekly_hours_viewed         Float64,
    weekly_views                Nullable(Float64),
    runtime                     Nullable(Float64),
    cumulative_weeks_in_top_10  UInt16,
    is_english                  Bool,
    content_type                LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYear(week)
ORDER BY (week, category, weekly_rank);

CREATE TABLE IF NOT EXISTS raw.netflix_top10_countries
(
    country_name                LowCardinality(String),
    country_iso2                LowCardinality(String),
    week                        Date,
    category                    LowCardinality(String),
    weekly_rank                 UInt8,
    show_title                  String,
    season_title                Nullable(String),
    cumulative_weeks_in_top_10  UInt16,
    content_type                LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYear(week)
ORDER BY (country_iso2, week, category, weekly_rank);

CREATE TABLE IF NOT EXISTS raw.dim_title
(
    title_key       String,
    show_title      String,
    content_type    LowCardinality(String),
    tconst          Nullable(String),
    match_method    LowCardinality(String),
    is_english      Bool,
    runtime_hours   Nullable(Float64),
    title_type      Nullable(String),
    start_year      Nullable(Int32),
    genres          Array(String),
    average_rating  Nullable(Float64),
    num_votes       Nullable(Int64)
)
ENGINE = MergeTree
ORDER BY title_key;

CREATE TABLE IF NOT EXISTS raw.kadr_users
(
    user_id             UInt64,
    install_ts          DateTime64(3, 'UTC'),
    platform            LowCardinality(String),
    region              LowCardinality(String),
    channel             LowCardinality(String),
    app_version         LowCardinality(String),
    pre_install_visits  UInt16
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(install_ts)
ORDER BY (user_id);

CREATE TABLE IF NOT EXISTS raw.kadr_app_events
(
    event_id     UInt64,
    user_id      UInt64,
    event_ts     DateTime64(3, 'UTC'),
    event_name   LowCardinality(String),
    platform     LowCardinality(String),
    app_version  LowCardinality(String),
    screen       LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(event_ts)
ORDER BY (event_name, toDate(event_ts), user_id);

CREATE TABLE IF NOT EXISTS raw.kadr_subscriptions
(
    sub_id         UInt64,
    user_id        UInt64,
    plan           LowCardinality(String),
    price_rub      Float64,
    start_ts       DateTime64(3, 'UTC'),
    end_ts         DateTime64(3, 'UTC'),
    is_trial       Bool,
    status         LowCardinality(String),
    cancel_reason  Nullable(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(start_ts)
ORDER BY (user_id, start_ts);

CREATE TABLE IF NOT EXISTS raw.kadr_payments
(
    payment_id  UInt64,
    user_id     UInt64,
    sub_id      UInt64,
    paid_ts     DateTime64(3, 'UTC'),
    amount_rub  Float64,
    is_refund   Bool
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(paid_ts)
ORDER BY (user_id, paid_ts);

CREATE TABLE IF NOT EXISTS raw.kadr_views
(
    view_id          UInt64,
    user_id          UInt64,
    title_key        String,
    started_ts       DateTime64(3, 'UTC'),
    minutes_watched  Float64,
    device           LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(started_ts)
ORDER BY (user_id, started_ts);

CREATE TABLE IF NOT EXISTS raw.kadr_marketing_spend
(
    date         Date,
    channel      LowCardinality(String),
    spend_rub    Float64,
    impressions  UInt64,
    clicks       UInt64
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(date)
ORDER BY (channel, date);

CREATE TABLE IF NOT EXISTS raw.kadr_experiment_assignments
(
    user_id        UInt64,
    experiment_id  LowCardinality(String),
    variant        LowCardinality(String),
    assigned_ts    DateTime64(3, 'UTC')
)
ENGINE = MergeTree
ORDER BY (experiment_id, user_id);
