select
    concat(content_type, ':', show_title) as title_key,
    country_name,
    country_iso2,
    week,
    category,
    weekly_rank,
    show_title,
    season_title,
    cumulative_weeks_in_top_10,
    content_type
from {{ source('raw', 'netflix_top10_countries') }}
