-- Пользователь × выручка: всего, за первые 30/90/180 дней после установки.
-- В ClickHouse LEFT JOIN без совпадения даёт значения по умолчанию, поэтому
-- признак «платёж есть» — payment_id > 0.
select
    u.user_id as user_id,
    any(u.install_ts) as install_ts,
    any(u.install_date) as install_date,
    any(u.channel) as channel,
    any(u.region) as region,
    any(u.platform) as platform,
    countIf(p.payment_id > 0 and not p.is_refund) as n_payments,
    minIf(p.paid_ts, p.payment_id > 0) as first_paid_ts,
    sum(p.net_amount_rub) as revenue_total,
    sumIf(p.net_amount_rub, p.paid_ts < u.install_ts + toIntervalDay(30)) as revenue_30d,
    sumIf(p.net_amount_rub, p.paid_ts < u.install_ts + toIntervalDay(90)) as revenue_90d,
    sumIf(p.net_amount_rub, p.paid_ts < u.install_ts + toIntervalDay(180)) as revenue_180d
from {{ ref('stg_users') }} as u
left join {{ ref('stg_payments') }} as p on u.user_id = p.user_id
group by u.user_id
