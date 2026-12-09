{{ config(order_by='title_key') }}
select * from {{ ref('stg_dim_title') }}
