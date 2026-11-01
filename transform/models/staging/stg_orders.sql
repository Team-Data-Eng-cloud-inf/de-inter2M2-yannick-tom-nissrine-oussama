-- One row per order_id.
-- Fixes: rows landed twice by an at-least-once connector re-run (same
--   order_id): keeps the first one extracted.
-- Drops: bronze metadata (order_month partition column).
-- Leaves alone: the source's duplicated orders (every historical order has a
--   twin under another order_id). Telling a twin from a repeat purchase needs
--   the order lines: see int_orders_deduplicated.
select
    order_id,
    buyer_id,
    payment_id,
    discount_id,
    order_date
from {{ source('bronze', 'orders') }}
qualify row_number() over (partition by order_id order by _extracted_at) = 1
