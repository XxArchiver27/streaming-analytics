{{ config(severity='warn') }}
-- Доля тайтлов Netflix, сопоставленных с IMDb, должна быть не ниже 70%.
select countIf(tconst is not null) / count() as match_rate
from {{ ref('stg_dim_title') }}
having match_rate < 0.7
