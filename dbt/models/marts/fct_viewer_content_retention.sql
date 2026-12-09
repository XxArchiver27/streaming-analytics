{{ config(order_by='user_id') }}
-- Платящие пользователи: доля неанглоязычного контента в просмотрах и отток.
with v as (
    select
        v.user_id as user_id,
        count() as views,
        countIf(not d.is_english) / count() as non_english_share,
        sum(v.minutes_watched) as minutes_watched
    from {{ ref('stg_views') }} as v
    inner join {{ ref('stg_dim_title') }} as d on v.title_key = d.title_key
    group by v.user_id
),

s as (
    select
        user_id,
        min(start_ts) as first_paid_ts,
        argMax(status, end_ts) as last_status,
        sum(dateDiff('day', start_ts, end_ts)) as paid_days,
        countIf(status = 'cancelled') as cancellations
    from {{ ref('stg_subscriptions') }}
    where not is_trial
    group by user_id
)

select
    s.user_id as user_id,
    s.first_paid_ts as first_paid_ts,
    s.paid_days as paid_days,
    s.cancellations as cancellations,
    s.last_status = 'cancelled' as churned,
    v.views as views,
    v.non_english_share as non_english_share,
    v.minutes_watched as minutes_watched,
    u.channel as channel,
    u.region as region,
    u.platform as platform
from s
inner join v on s.user_id = v.user_id
inner join {{ ref('stg_users') }} as u on s.user_id = u.user_id
