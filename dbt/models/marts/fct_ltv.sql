{{ config(order_by='(cohort_month, channel, month_number)') }}
-- Накопленная выручка на установку (LTV) по когортам установки и каналам.
with rev as (
    select
        toStartOfMonth(u.install_date) as cohort_month,
        u.channel as channel,
        toUInt16(intDiv(dateDiff('day', u.install_ts, p.paid_ts), 30)) as month_number,
        sum(p.net_amount_rub) as revenue
    from {{ ref('stg_payments') }} as p
    inner join {{ ref('stg_users') }} as u on p.user_id = u.user_id
    group by cohort_month, channel, month_number
),

sizes as (
    select
        toStartOfMonth(install_date) as cohort_month,
        channel,
        count() as installs
    from {{ ref('stg_users') }}
    group by cohort_month, channel
)

select
    r.cohort_month as cohort_month,
    r.channel as channel,
    r.month_number as month_number,
    r.revenue as revenue,
    s.installs as installs,
    sum(r.revenue) over (
        partition by r.cohort_month, r.channel order by r.month_number
        rows between unbounded preceding and current row
    ) / s.installs as ltv_per_install
from rev as r
inner join sizes as s on r.cohort_month = s.cohort_month and r.channel = s.channel
