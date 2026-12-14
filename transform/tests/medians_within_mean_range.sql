-- A district-month median above 10x its mean is impossible for real prices; it would mean a broken aggregation.
select district, month from {{ ref('district_monthly') }} where median_price > 10 * mean_price
