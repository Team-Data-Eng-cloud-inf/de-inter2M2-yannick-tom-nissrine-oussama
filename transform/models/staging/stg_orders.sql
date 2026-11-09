-- One row per order_id.
-- Fixes: rows landed twice by an at-least-once connector re-run (same
--   order_id): keeps the first one extracted.
-- Drops: bronze metadata (order_month partition column).
-- Leaves alone: the source's duplicated orders (every historical order has a
--   twin under another order_id). Telling a twin from a repeat purchase needs
--   the order lines: see int_orders_deduplicated.
-- Erasure (lesson 10): an erased buyer's orders stay (they are revenue, and
--   gold carries no person), but buyer_id and payment_id are blanked, so
--   nothing in silver or gold links them back. buyer_erased says why the id
--   is NULL.
select
    order_id,
    if(erased, null, buyer_id) as buyer_id,
    if(erased, null, payment_id) as payment_id,
    discount_id,
    order_date,
    erased as buyer_erased
from (
    select *, ifnull(to_hex(sha256(buyer_id)) in (select buyer_hash from {{ ref('erasure_requests') }}), false) as erased
    from {{ source('bronze', 'orders') }}
)
qualify row_number() over (partition by order_id order by _extracted_at) = 1
