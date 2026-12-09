select
    title_key,
    show_title,
    content_type,
    tconst,
    match_method,
    is_english,
    runtime_hours,
    title_type,
    start_year,
    genres,
    average_rating,
    num_votes
from {{ source('raw', 'dim_title') }}
