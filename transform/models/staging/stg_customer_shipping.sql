-- One row per (address_id, c_id).
-- Fixes: is_default arrives as the text '0' / '1': turned into a boolean.
-- Fixes: rows landed twice by a connector re-run.
select
    address_id,
    c_id,
    is_default = '1' as is_default
from {{ source('bronze', 'customer_shipping') }}
-- Erasure (lesson 10): an erased customer's addresses: dropped.
where not ifnull(to_hex(sha256(c_id)) in (select buyer_hash from {{ ref('erasure_requests') }}), false)
qualify row_number() over (partition by address_id, c_id order by _extracted_at) = 1
