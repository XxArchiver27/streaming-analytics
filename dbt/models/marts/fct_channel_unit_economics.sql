{{ config(order_by='(month, channel)') }}
-- Юнит-экономика каналов по месяцам установки: CAC, конверсия в оплату, выручка 180 дней.
with users as (
    select
        toStartOfMonth(r.install_date) as month,
        r.channel as channel,
        count() as installs,
        countIf(f.trial_start) as trials,
        countIf(r.n_payments > 0) as payers,
        sum(r.revenue_90d) as revenue_90d,
        sum(r.revenue_180d) as revenue_180d,
        sum(r.revenue_total) as revenue_to_date
    from {{ ref('int_user_revenue') }} as r
    inner join {{ ref('fct_funnel') }} as f on r.user_id = f.user_id
    group by month, channel
),

spend as (
    select
        toStartOfMonth(date) as month,
        channel,
        sum(spend_rub) as spend_rub
    from {{ ref('stg_marketing_spend') }}
    group by month, channel
)

select
    u.month as month,
    u.channel as channel,
    u.installs as installs,
    u.trials as trials,
    u.payers as payers,
    s.spend_rub as spend_rub,
    if(u.installs > 0, s.spend_rub / u.installs, 0) as cac_install,
    if(u.payers > 0, s.spend_rub / u.payers, 0) as cac_payer,
    u.revenue_90d as revenue_90d,
    u.revenue_180d as revenue_180d,
    u.revenue_to_date as revenue_to_date,
    if(s.spend_rub > 0, u.revenue_180d / s.spend_rub, null) as roas_180d
from users as u
left join spend as s on u.month = s.month and u.channel = s.channel
