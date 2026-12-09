select
    payment_id,
    user_id,
    sub_id,
    paid_ts,
    toDate(paid_ts, 'Europe/Moscow') as paid_date,
    amount_rub,
    is_refund,
    if(is_refund, 0, amount_rub) as net_amount_rub
from {{ source('raw', 'kadr_payments') }}
