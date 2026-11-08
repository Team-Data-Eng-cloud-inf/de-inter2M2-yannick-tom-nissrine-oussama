{{ config(materialized='table') }}
-- Stored as a table, not a view, since lesson 9 (docs/costs.md, section 5):
-- read by 4 tests and 1 model per build, and each read re-scanned every
-- daily catalogue snapshot in bronze (10 copies, 164 MiB, for 42,858 products).
-- A view re-ran this query for every test and model that read it.
-- One row per p_id: the latest catalogue snapshot.
-- Fixes: product is a full refresh, so bronze holds one copy per connector
--   run (2 on 2026-11-01, 85,716 rows for 42,858 products): keeps the newest.
-- Fixes: 6 products have an empty name: turned into NULL, so the not_null
--   test can count them instead of an empty string passing it.
-- Fixes: price arrives as text at full floating-point precision (more than
--   NUMERIC's 9 decimals): cast to BIGNUMERIC to keep every digit.
select
    p_id,
    nullif(trim(p_name), '') as p_name,
    cast(price as bignumeric) as catalogue_price,
    qty as stock_qty,
    category_id
from {{ source('bronze', 'product') }}
qualify row_number() over (partition by p_id order by ingest_date desc, _extracted_at desc) = 1
