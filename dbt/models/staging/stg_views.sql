select
    view_id,
    user_id,
    title_key,
    started_ts,
    toDate(started_ts, 'Europe/Moscow') as view_date,
    minutes_watched,
    device
from {{ source('raw', 'kadr_views') }}
