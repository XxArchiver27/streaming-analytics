{{ config(order_by='(title_key, country_iso2)') }}
-- Распространение по странам: когда тайтл попал в Top 10 страны относительно глобального дебюта.
with c as (
    select
        title_key,
        country_iso2,
        any(country_name) as country_name,
        min(week) as first_week_country,
        uniqExact(week) as weeks_in_top10,
        min(weekly_rank) as best_rank
    from {{ ref('stg_top10_countries') }}
    group by title_key, country_iso2
),

g as (
    select
        title_key,
        min(week) as global_debut,
        any(is_english) as is_english
    from {{ ref('int_title_week') }}
    group by title_key
)

select
    c.title_key as title_key,
    c.country_iso2 as country_iso2,
    c.country_name as country_name,
    c.first_week_country as first_week_country,
    c.weeks_in_top10 as weeks_in_top10,
    c.best_rank as best_rank,
    g.global_debut as global_debut,
    g.is_english as is_english,
    toInt32(dateDiff('week', g.global_debut, c.first_week_country)) as lag_weeks
from c
inner join g on c.title_key = g.title_key
