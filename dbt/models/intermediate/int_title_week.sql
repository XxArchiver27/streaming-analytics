-- Глобальный Top 10: несколько сезонов одного шоу в одну неделю сводятся в одну строку.
select
    title_key,
    any(show_title) as show_title,
    any(content_type) as content_type,
    any(is_english) as is_english,
    week,
    min(weekly_rank) as best_rank,
    sum(weekly_hours_viewed) as hours_viewed,
    sum(weekly_views) as views
from {{ ref('stg_top10_global') }}
group by title_key, week
