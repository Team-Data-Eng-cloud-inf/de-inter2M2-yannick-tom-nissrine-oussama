-- Acceptance criterion: the daily-demand table loses and invents no unit.
-- Units in fct_daily_demand must equal units in fct_order_items exactly.
select
    (select sum(units_sold) from {{ ref('fct_daily_demand') }}) as demand_units,
    (select sum(qty) from {{ ref('fct_order_items') }}) as line_units
from (select 1)
where (select sum(units_sold) from {{ ref('fct_daily_demand') }})
   != (select sum(qty) from {{ ref('fct_order_items') }})
