select
    user_id,
    experiment_id,
    variant,
    assigned_ts
from {{ source('raw', 'kadr_experiment_assignments') }}
