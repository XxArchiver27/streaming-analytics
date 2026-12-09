select
    user_id,
    install_ts,
    toDate(install_ts, 'Europe/Moscow') as install_date,
    platform,
    region,
    channel,
    app_version,
    pre_install_visits
from {{ source('raw', 'kadr_users') }}
