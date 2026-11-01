-- One row per country a buyer can be in, plus 'ZZ' for buyers with no
-- default address yet (new sign-ups).
select distinct country_code, country_name
from {{ ref('stg_shipping_details') }}
union all
select 'ZZ', 'Unknown'
