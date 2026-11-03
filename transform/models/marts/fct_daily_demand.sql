{{ config(
    partition_by={'field': 'order_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['p_id', 'country_code']
) }}
-- The table the ML team asked for: units sold per product, per country, per day.
-- Only days with a sale have a row (see docs/model/star-daily-demand.md).
select
    p_id,
    country_code,
    order_date,
    sum(qty) as units_sold,
    sum(revenue) as revenue_eur,
    count(*) as order_lines
from {{ ref('fct_order_items') }}
group by p_id, country_code, order_date
