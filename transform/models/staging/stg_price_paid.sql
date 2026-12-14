-- Typed, labelled, address assembled. Category B (repossessions, buy-to-let, company buyers) kept but flagged.
select
  transaction_id,
  price,
  transfer_date,
  upper(postcode) as postcode,
  nullif(split_part(upper(postcode), ' ', 1), '') as outward_code,
  case property_type when 'D' then 'detached' when 'S' then 'semi_detached' when 'T' then 'terraced'
                     when 'F' then 'flat' else 'other' end as property_type,
  new_build,
  case tenure when 'F' then 'freehold' when 'L' then 'leasehold' else 'unknown' end as tenure,
  concat_ws(', ', nullif(concat_ws(' ', saon, paon), ''), street, locality) as address,
  initcap(town) as town,
  upper(district) as district,
  upper(county) as county,
  ppd_category = 'A' as standard_price_paid,
  is_deleted,
  updated_at
from {{ source('raw', 'price_paid') }}
