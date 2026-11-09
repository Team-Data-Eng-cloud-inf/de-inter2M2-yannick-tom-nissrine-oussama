-- One row per (p_id, review_id).
-- Fixes: pairs landed twice by a connector re-run.
select
    p_id,
    review_id
from {{ source('bronze', 'product_reviews') }}
-- Erasure (lesson 10): the links to an erased buyer's reviews go with them.
where review_id not in (
    select review_id from {{ source('bronze', 'review') }}
    where review_id is not null and ifnull(to_hex(sha256(buyer_id)) in (select buyer_hash from {{ ref('erasure_requests') }}), false)
)
qualify row_number() over (partition by p_id, review_id order by _extracted_at) = 1
