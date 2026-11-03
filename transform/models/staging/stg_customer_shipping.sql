-- One row per (address_id, c_id).
-- Fixes: is_default arrives as the text '0' / '1': turned into a boolean.
-- Fixes: rows landed twice by a connector re-run.
select
    address_id,
    c_id,
    is_default = '1' as is_default
from {{ source('bronze', 'customer_shipping') }}
qualify row_number() over (partition by address_id, c_id order by _extracted_at) = 1
