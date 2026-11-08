{{ config(materialized='table') }}
-- Stored as a table, not a view, since lesson 9 (docs/costs.md, section 5):
-- the twin rule (a window over every order) ran again for each of its 4
-- tests and for fct_order_items.
-- A view re-ran this query for every test and model that read it.
-- One row per order_id, with is_twin: true for the source's duplicated orders.
--
-- The defect: every historical order exists twice. The twin has another
-- order_id, the same buyer, the same payment card and the same lines, and is
-- dated 0 to 4 days after the original (company dataset card).
--
-- The rule: an order is a twin if the same buyer, with the same payment_id,
-- placed an order with exactly the same basket (products and quantities) 0 to
-- 4 days earlier. Checked on the legacy export before writing this model:
-- it flags all 111,322 known twins and 4 genuine repeat purchases (0.004 %).
-- "Same buyer, same day" (lesson 4's exercise) caught only 7,468.
--
-- Not filtered here: marts filter on is_twin, so the flag stays inspectable.
with baskets as (
    select
        order_id,
        string_agg(concat(p_id, 'x', cast(qty as string)), '|' order by p_id) as basket
    from {{ ref('stg_order_items') }}
    group by order_id
),

orders as (
    select o.*, b.basket
    from {{ ref('stg_orders') }} as o
    left join baskets as b using (order_id)
),

previous as (
    select
        *,
        lag(order_date) over (
            partition by buyer_id, coalesce(cast(payment_id as string), 'none'), basket
            order by order_date, order_id
        ) as previous_same_basket_date
    from orders
)

select
    order_id,
    buyer_id,
    payment_id,
    order_date,
    basket is not null
        and previous_same_basket_date is not null
        and date_diff(order_date, previous_same_basket_date, day) between 0 and 4
        as is_twin
from previous
