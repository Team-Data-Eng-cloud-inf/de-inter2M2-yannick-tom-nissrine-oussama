{{ config(
    partition_by={'field': 'order_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['p_id']
) }}
-- One row per product per genuine order. Twins removed; country from the
-- buyer's default address ('ZZ' when the buyer has none yet). No buyer
-- identifier: gold carries the country, not the person.
select
    oi.order_id,
    oi.p_id,
    o.order_date,
    coalesce(bc.country_code, 'ZZ') as country_code,
    oi.qty,
    oi.unit_price,
    oi.qty * oi.unit_price as revenue
from {{ ref('stg_order_items') }} as oi
join {{ ref('int_orders_deduplicated') }} as o using (order_id)
left join {{ ref('int_buyer_country') }} as bc on bc.c_id = o.buyer_id
where not o.is_twin
