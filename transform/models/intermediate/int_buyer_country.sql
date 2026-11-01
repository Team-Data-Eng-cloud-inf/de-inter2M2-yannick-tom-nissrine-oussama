-- One row per customer: the country of their default shipping address.
--
-- The fan-out this prevents: a buyer has 1 to 3 addresses, so joining orders
-- to addresses multiplies order lines by up to three. The data has a rule that
-- picks one: is_default. Checked on the legacy export: every one of the
-- 100,000 buyers has exactly one default address. The uniqueness test on c_id
-- fails the build if that ever stops being true.
select
    cs.c_id,
    sd.country_code,
    sd.country_name
from {{ ref('stg_customer_shipping') }} as cs
join {{ ref('stg_shipping_details') }} as sd using (address_id)
where cs.is_default
