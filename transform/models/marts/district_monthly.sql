{{ config(post_hook=["create index if not exists district_monthly_pk on {{ this }} (district, month)"]) }}
-- Standard price paid only (category A), so repossessions and portfolio sales do not skew medians.
select
  district,
  date_trunc('month', transfer_date)::date as month,
  count(*) as sales,
  round(percentile_cont(0.5) within group (order by price))::int as median_price,
  round(avg(price))::int as mean_price,
  count(*) filter (where property_type = 'detached') as detached,
  count(*) filter (where property_type = 'semi_detached') as semi_detached,
  count(*) filter (where property_type = 'terraced') as terraced,
  count(*) filter (where property_type = 'flat') as flat
from {{ ref('fct_sales') }}
where not is_deleted and standard_price_paid and district is not null
group by 1, 2
