{{ config(order_by='(cohort_month, user_id)') }}
-- Воронка на уровне пользователя: установка → онбординг → регистрация → триал → оплата.
with ev as (
    select
        user_id,
        groupUniqArray(event_name) as names
    from {{ ref('stg_app_events') }}
    group by user_id
),

paid as (
    select distinct user_id from {{ ref('stg_subscriptions') }} where not is_trial
)

select
    u.user_id as user_id,
    u.install_date as install_date,
    toStartOfMonth(u.install_date) as cohort_month,
    u.platform as platform,
    u.channel as channel,
    u.region as region,
    u.app_version as app_version,
    has(ev.names, 'onboarding_view') as onboarding_view,
    has(ev.names, 'onboarding_complete') as onboarding_complete,
    has(ev.names, 'registration') as registration,
    has(ev.names, 'trial_start') as trial_start,
    u.user_id in (select user_id from paid) as paid
from {{ ref('stg_users') }} as u
left join ev on u.user_id = ev.user_id
