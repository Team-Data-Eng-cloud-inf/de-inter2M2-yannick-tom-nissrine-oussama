-- One row per product: its reviews aggregated.
--
-- The fan-out this prevents: a product has many reviews (up to hundreds), and
-- no rule in the data picks "the" review. Joining reviews to order lines
-- multiplies lines by the number of reviews (lesson 5's exercise: 408,560
-- lines became 8.9 million). So reviews are aggregated to the product first,
-- and gold joins one-to-one.
select
    pr.p_id,
    count(*) as review_count,
    avg(r.rating) as avg_rating
from {{ ref('stg_product_reviews') }} as pr
join {{ ref('stg_review') }} as r using (review_id)
group by pr.p_id
