-- One row per (p_id, review_id).
-- Fixes: pairs landed twice by a connector re-run.
select
    p_id,
    review_id
from {{ source('bronze', 'product_reviews') }}
qualify row_number() over (partition by p_id, review_id order by _extracted_at) = 1
