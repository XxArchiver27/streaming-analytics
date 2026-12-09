{{ config(order_by='(date, platform)') }}
-- Активность по дням (Europe/Moscow): DAU, просмотры, поиск.
select
    event_date as date,
    platform,
    uniqExact(user_id) as dau,
    countIf(event_name = 'play') as plays,
    countIf(event_name = 'title_view') as title_views,
    countIf(event_name = 'search') as searches,
    count() as events
from {{ ref('stg_app_events') }}
where event_name != 'install'
group by date, platform
