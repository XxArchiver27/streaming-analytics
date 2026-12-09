-- Каждая неделя между первой и последней должна быть в глобальном Top 10.
with weeks as (select distinct week from {{ ref('stg_top10_global') }}),

bounds as (
    select
        min(week) as mn,
        max(week) as mx
    from weeks
)

select addWeeks(mn, n) as missing_week
from bounds
array join range(toUInt32(dateDiff('week', mn, mx) + 1)) as n
where addWeeks(mn, n) not in (select week from weeks)
