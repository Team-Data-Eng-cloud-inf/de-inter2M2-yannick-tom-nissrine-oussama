-- One row per calendar day, from the first to the last order date.
with bounds as (
    select min(order_date) as first_day, max(order_date) as last_day
    from {{ ref('stg_orders') }}
)
select
    day as date_day,
    extract(isoyear from day) as iso_year,
    extract(isoweek from day) as iso_week,
    extract(month from day) as month,
    extract(quarter from day) as quarter,
    extract(year from day) as year,
    format_date('%A', day) as day_of_week,
    extract(dayofweek from day) in (1, 7) as is_weekend
from bounds, unnest(generate_date_array(first_day, last_day)) as day
