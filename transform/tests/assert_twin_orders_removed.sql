-- Acceptance criterion: revenue is not double-counted.
-- The historical export holds 222,644 orders (ids 1..222,644), half of them
-- twins: 111,322 genuine orders. The twin rule also catches 4 genuine repeat
-- purchases (checked on the export), so between 111,318 and 111,322 historical
-- orders must survive. Returns a row (= fails) otherwise.
select count(*) as kept_historical_orders
from {{ ref('int_orders_deduplicated') }}
where order_id <= 222644 and not is_twin
having count(*) not between 111318 and 111322
