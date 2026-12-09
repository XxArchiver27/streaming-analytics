{{ config(severity='warn') }}
-- Сбои логирования: день, когда у платформы событий меньше 40% от среднего за 7 предыдущих
-- дней, либо нет вовсе.
with days as (
    select
        event_date,
        platform,
        count() as n
    from {{ ref('stg_app_events') }}
    group by event_date, platform
),

bounds as (
    select
        min(event_date) as mn,
        max(event_date) as mx
    from days
),

grid as (
    select
        addDays(mn, n) as event_date,
        p as platform
    from bounds
    array join range(toUInt32(dateDiff('day', mn, mx) + 1)) as n
    cross join (select distinct platform as p from days) as plats
),

filled as (
    select
        g.event_date as event_date,
        g.platform as platform,
        d.n as n
    from grid as g
    left join days as d on g.event_date = d.event_date and g.platform = d.platform
),

scored as (
    select
        event_date,
        platform,
        n,
        avg(n) over (
            partition by platform order by event_date
            rows between 7 preceding and 1 preceding
        ) as prev_avg
    from filled
)

select
    event_date,
    platform,
    n,
    prev_avg
from scored
where
    prev_avg > 50 and n < 0.4 * prev_avg
    and event_date < (select max(event_date) from days)  -- последний день неполный
