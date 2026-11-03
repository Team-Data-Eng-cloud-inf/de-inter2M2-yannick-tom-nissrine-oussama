# Acceptance criteria

What must be true for the warehouse to be usable, and the test that checks it.
Tests run on every `dbt build` (2026-11-02: **72 pass, 1 warn, 0 error** out of
73 nodes). A failing test stops everything downstream of it: a broken fact is
never published.

| # | Criterion | Test(s) | Where | Status |
|---|---|---|---|---|
| 1 | **Revenue is not double-counted**: every historical order counted once, though the source holds each one twice | `assert_twin_orders_removed`: 111,318–111,322 of the 222,644 historical orders survive | `transform/tests/` | pass |
| 2 | Each order line counted once (no fan-out from addresses or reviews) | `unique_combination_of_columns (order_id, p_id)` on `fct_order_items` and `stg_order_items` | `_marts.yml`, `_staging.yml` | pass |
| 3 | The ML table has one row per product, country and day | `unique_combination_of_columns (p_id, country_code, order_date)` on `fct_daily_demand` | `_marts.yml` | pass |
| 4 | The daily-demand table loses and invents no unit | `assert_daily_demand_matches_order_lines`: total units equal in both facts | `transform/tests/` | pass |
| 5 | **Every order line has a product** | `relationships` from `fct_order_items.p_id` and `fct_daily_demand.p_id` to `dim_product` | `_marts.yml` | pass |
| 6 | Every order line has a known date and country | `relationships` to `dim_date` and `dim_country`; `not_null` on both | `_marts.yml` | pass |
| 7 | One country per buyer | `unique` on `int_buyer_country.c_id` (every buyer has exactly one default address) | `_intermediate.yml` | pass |
| 8 | Countries are the six we sell in | `accepted_values` on `stg_shipping_details.country_code` | `_staging.yml` | pass |
| 9 | **Ratings are between 1 and 5** | `accepted_values [1..5]` on `stg_review.rating`; `accepted_range 1–5` on `int_product_ratings.avg_rating` | `_staging.yml`, `_intermediate.yml` | pass |
| 10 | Quantities and prices make sense | `accepted_range` qty ≥ 1, unit_price ≥ 0, revenue ≥ 0, units_sold ≥ 1 | `_staging.yml`, `_marts.yml` | pass |
| 11 | **Data is no more than a day old** | Source freshness on `orders` and `order_items`: warn 26 h, error 48 h (other thresholds and their reasons in `sources.yml`) | `models/sources.yml` | pass |
| 12 | **Every product has a name** | `not_null` on `stg_product.p_name`, after blank names are turned into NULL | `_staging.yml` | **warn: 6 products have no name in the source.** Set to warn, not error: a nameless product must not stop the daily demand. The six stay visible on every build |
| 13 | Every key is unique and present | `unique` + `not_null` (or `unique_combination_of_columns`) on every model's grain key | all YAML | pass |

## Criteria we could not turn into a test, and why

| Criterion | Why it is not a test | What we do instead |
|---|---|---|
| **No personal data in gold** | A test can check that a column is absent, but not that a free-text or renamed column holds no personal data. Listing forbidden column names would pass the day someone adds `buyer_email` | Enforced by construction: staging selects columns by name, and `stg_shipping_details` drops street, phone and postcode. Gold holds no buyer identifier. Classified and enforced in lesson 10 |
| **Passwords and card numbers never land** | They are stopped before bronze, outside dbt | `ingestion/check_bronze.py` reports `blocked_columns_found: []` (2026-11-01) |
| **The twin rule is right for live orders** | The test knows the truth only for the historical export (ids ≤ 222,644). For new orders there is no answer key | The rule is documented in `int_orders_deduplicated`; a rise in `is_twin` among new orders is the signal to look |
| **The clickstream is deduplicated correctly** | No model reads the clickstream yet | ADR-0003 fixes the key, (`event_id`, `emitted_at`), for when one does |
