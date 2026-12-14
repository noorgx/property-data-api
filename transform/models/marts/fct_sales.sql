{{ config(
    materialized='incremental', unique_key='transaction_id', incremental_strategy='merge',
    post_hook=[
      "create index if not exists fct_sales_recent on {{ this }} (transfer_date desc, transaction_id desc) where not is_deleted",
      "create index if not exists fct_sales_district on {{ this }} (district, transfer_date desc, transaction_id desc) where not is_deleted",
      "create index if not exists fct_sales_postcode on {{ this }} (postcode text_pattern_ops) where not is_deleted",
      "analyze {{ this }}"
    ]) }}
-- Incremental: only rows changed since the last build. Deletions arrive as is_deleted = true (the API filters them).
select * from {{ ref('stg_price_paid') }}
{% if is_incremental() %}
where updated_at > (select coalesce(max(updated_at), '-infinity') from {{ this }})
{% endif %}
