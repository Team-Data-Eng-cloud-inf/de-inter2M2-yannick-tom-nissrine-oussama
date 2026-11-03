-- One row per product: the latest catalogue snapshot, with its reviews
-- aggregated (one-to-one, see int_product_ratings).
select
    p.p_id,
    p.p_name,
    p.category_id,
    p.catalogue_price,
    coalesce(r.review_count, 0) as review_count,
    r.avg_rating
from {{ ref('stg_product') }} as p
left join {{ ref('int_product_ratings') }} as r using (p_id)
