{{ config(order_by='(experiment_id, user_id)') }}
-- Пользователи эксперимента с метриками и ковариатой для CUPED (визиты до установки).
select
    a.experiment_id as experiment_id,
    a.user_id as user_id,
    a.variant as variant,
    a.assigned_ts as assigned_ts,
    f.platform as platform,
    f.channel as channel,
    u.pre_install_visits as pre_install_visits,
    f.registration as registration,
    f.trial_start as trial_start,
    f.paid as paid,
    r.revenue_30d as revenue_30d,
    r.revenue_90d as revenue_90d
from {{ ref('stg_experiment_assignments') }} as a
inner join {{ ref('fct_funnel') }} as f on a.user_id = f.user_id
inner join {{ ref('stg_users') }} as u on a.user_id = u.user_id
inner join {{ ref('int_user_revenue') }} as r on a.user_id = r.user_id
