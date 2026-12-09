-- Дубли событий (инцидент логирования) убираются по event_id.
select
    event_id,
    user_id,
    event_ts,
    toDate(event_ts, 'Europe/Moscow') as event_date,
    event_name,
    platform,
    app_version,
    screen
from {{ source('raw', 'kadr_app_events') }}
limit 1 by event_id
