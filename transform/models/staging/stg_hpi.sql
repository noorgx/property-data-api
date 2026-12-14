select month, region_name, area_code, average_price, hpi_index, change_12m_pct, sales_volume,
       detached_price, semi_detached_price, terraced_price, flat_price
from {{ source('raw', 'hpi') }}
