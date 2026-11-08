-- One row per address_id.
-- Fixes: country arrives as an English name: adds the ISO 3166 code gold uses.
-- Drops, on purpose: street_address, phone, zip, city, state. They are direct
--   or indirect personal data (data dictionary) and no model needs them: the
--   daily-demand table needs the country only. Not selecting them here is how
--   they stay out of silver and gold.
select
    address_id,
    country as country_name,
    case country
        when 'France' then 'FR'
        when 'Germany' then 'DE'
        when 'Italy' then 'IT'
        when 'Spain' then 'ES'
        when 'Netherlands' then 'NL'
        when 'Belgium' then 'BE'
    end as country_code
from {{ source('bronze', 'shipping_details') }}
-- Erasure (lesson 10): the addresses of an erased customer: dropped.
where address_id not in (
    select address_id from {{ source('bronze', 'customer_shipping') }}
    where address_id is not null and ifnull(to_hex(sha256(c_id)) in (select buyer_hash from {{ ref('erasure_requests') }}), false)
)
qualify row_number() over (partition by address_id order by _extracted_at) = 1
