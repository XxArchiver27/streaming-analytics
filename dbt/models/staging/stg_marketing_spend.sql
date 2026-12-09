select
    date,
    channel,
    spend_rub,
    impressions,
    clicks
from {{ source('raw', 'kadr_marketing_spend') }}
