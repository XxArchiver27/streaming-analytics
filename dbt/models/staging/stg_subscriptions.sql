select
    sub_id,
    user_id,
    plan,
    price_rub,
    start_ts,
    end_ts,
    is_trial,
    status,
    cancel_reason
from {{ source('raw', 'kadr_subscriptions') }}
