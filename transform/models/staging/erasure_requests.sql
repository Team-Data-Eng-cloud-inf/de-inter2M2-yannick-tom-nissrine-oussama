-- The erasure list (lesson 10, docs/runbooks/erasure.md): one row per person
-- who asked to be erased. GRAIN: (buyer_hash).
--
-- It holds the SHA-256 of the buyer_id, never the identifier itself: the list
-- must not become one more copy of the people it protects. Staging models
-- compare to_hex(sha256(id)) with it and drop or blank that person's rows, so
-- silver and gold stay clean even though bronze and ytno_warehouse, reloaded
-- from bronze every day, still hold the person until bronze is rewritten.
--
-- A model, not a seed: the DAG mounts models/ over the dbt image, so a new
-- line here reaches the scheduled pipeline without a new image.
-- Add a request with: python governance/erasure.py request <buyer_id>
select buyer_hash, requested_on
from unnest(array<struct<buyer_hash string, requested_on date>>[
    -- ERASURE_REQUESTS (one line per request, kept in this order)
    ('00002742bb1896787df323b0348220b80e1217cd7368a0b5167fba26dfe7faae', date '2026-11-08')
]) 
