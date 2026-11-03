-- One row per review_id.
-- Fixes: blank review texts and titles: turned into NULL. In lesson 5's
--   exercise this was 124 texts: 14 empty strings and 110 single spaces.
-- Drops: buyer_id is kept (needed to count reviewers), the free text is kept
--   as is; both are personal data (data dictionary) and do not reach gold.
select
    review_id,
    buyer_id,
    nullif(trim(r_desc), '') as review_text,
    nullif(trim(title), '') as review_title,
    rating,
    seller_product_flag
from {{ source('bronze', 'review') }}
qualify row_number() over (partition by review_id order by _extracted_at) = 1
