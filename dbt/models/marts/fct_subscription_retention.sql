{{ config(order_by='(cohort_month, channel, region, month_number)') }}
-- Retention платящих: когорта = месяц первой оплаты; активен = есть оплата в месяце.
with pay as (
    select
        user_id,
        toStartOfMonth(paid_date) as month
    from {{ ref('stg_payments') }}
    where not is_refund
    group by user_id, month
),

first as (
    select
        user_id,
        min(month) as cohort_month
    from pay group by user_id
),

base as (
    select
        f.cohort_month,
        u.channel,
        u.region,
        f.user_id
    from first as f
    inner join {{ ref('stg_users') }} as u on f.user_id = u.user_id
),

sizes as (
    select
        cohort_month,
        channel,
        region,
        uniqExact(user_id) as cohort_size
    from base group by cohort_month, channel, region
)

select
    b.cohort_month as cohort_month,
    b.channel as channel,
    b.region as region,
    toUInt16(dateDiff('month', b.cohort_month, p.month)) as month_number,
    uniqExact(p.user_id) as active_payers,
    any(s.cohort_size) as cohort_size
from base as b
inner join pay as p on b.user_id = p.user_id
inner join sizes as s
    on b.cohort_month = s.cohort_month and b.channel = s.channel and b.region = s.region
group by cohort_month, channel, region, month_number
