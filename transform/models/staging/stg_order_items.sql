{{ config(materialized='table') }}
-- Stored as a table, not a view, since lesson 9 (docs/costs.md, section 5):
-- read by 5 tests and 2 models per build, each re-running the deduplication
-- of every order line ever landed.
-- A view re-ran this query for every test and model that read it.
-- One row per (order_id, p_id).
-- Fixes: price_at_purchase arrives as text (the connector keeps NUMERIC as
--   exact text, ADR-0003): cast to NUMERIC, which holds its two decimals.
-- Fixes: rows landed twice by a connector re-run: keeps the first extracted.
select
    order_id,
    p_id,
    qty,
    cast(price_at_purchase as numeric) as unit_price
from {{ source('bronze', 'order_items') }}
qualify row_number() over (partition by order_id, p_id order by _extracted_at) = 1
