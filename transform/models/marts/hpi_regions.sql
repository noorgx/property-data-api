{{ config(post_hook=["create index if not exists hpi_regions_pk on {{ this }} (area_code, month desc)"]) }}
select * from {{ ref('stg_hpi') }}
