{{ config(severity='warn') }}
-- Сигнал о дублях в сырых событиях (в staging они уже удалены).
select
    event_id,
    count() as n
from {{ source('raw', 'kadr_app_events') }}
group by event_id
having n > 1
