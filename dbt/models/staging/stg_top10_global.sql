select
    concat(content_type, ':', show_title) as title_key,
    week,
    category,
    weekly_rank,
    show_title,
    season_title,
    weekly_hours_viewed,
    weekly_views,
    runtime,
    cumulative_weeks_in_top_10,
    is_english,
    content_type
from {{ source('raw', 'netflix_top10_global') }}
