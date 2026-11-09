# Lineage

From `dbt docs generate` (2026-11-02, `transform/target/manifest.json`): every
model and the sources it reads. Run `bash transform/dbt.sh docs generate` and
open `transform/target/index.html` for the interactive graph.

```mermaid
flowchart LR
  classDef src fill:#eee,stroke:#999
  classDef silver fill:#e8eef7,stroke:#6b8bbf
  classDef gold fill:#f7efd9,stroke:#c49a2c

  s_orders[(bronze.orders)]:::src --> stg_orders:::silver
  s_items[(bronze.order_items)]:::src --> stg_order_items:::silver
  s_product[(bronze.product)]:::src --> stg_product:::silver
  s_review[(bronze.review)]:::src --> stg_review:::silver
  s_pr[(bronze.product_reviews)]:::src --> stg_product_reviews:::silver
  s_cs[(bronze.customer_shipping)]:::src --> stg_customer_shipping:::silver
  s_sd[(bronze.shipping_details)]:::src --> stg_shipping_details:::silver
  erasure_requests:::silver --> stg_orders
  erasure_requests --> stg_review
  erasure_requests --> stg_product_reviews
  erasure_requests --> stg_customer_shipping
  erasure_requests --> stg_shipping_details

  stg_orders --> int_orders_deduplicated:::silver
  stg_order_items --> int_orders_deduplicated
  stg_customer_shipping --> int_buyer_country:::silver
  stg_shipping_details --> int_buyer_country
  stg_review --> int_product_ratings:::silver
  stg_product_reviews --> int_product_ratings

  stg_order_items --> fct_order_items:::gold
  int_orders_deduplicated --> fct_order_items
  int_buyer_country --> fct_order_items
  fct_order_items --> fct_daily_demand:::gold
  stg_product --> dim_product:::gold
  int_product_ratings --> dim_product
  stg_orders --> dim_date:::gold
  stg_shipping_details --> dim_country:::gold
```

Grey: bronze sources (`ytno_warehouse`). Blue: silver (`ytno_silver`), views
except `stg_product`, `stg_order_items` and `int_orders_deduplicated`, stored as
tables since lesson 9 (ADR-0005, amendment). Gold: tables (`ytno_gold`).
`erasure_requests` (lesson 10) is the hashed list of people to erase, read by
five staging models ([erasure runbook](runbooks/erasure.md)).

## If our most upstream source changed shape tomorrow

The most upstream source is **`bronze.orders`**: it feeds the most models and
the ML team's table. Downstream of it, in order:

1. `stg_orders`: selects `order_id`, `buyer_id`, `payment_id`, `discount_id`,
   `order_date` **by name**.
2. `int_orders_deduplicated`: partitions by `buyer_id` and `payment_id`, orders
   by `order_date`: the twin rule depends on all three.
3. `dim_date`: its bounds come from `min(order_date)` and `max(order_date)`.
4. `fct_order_items`, then `fct_daily_demand`.

And the tests that would tell us: `unique` / `not_null` on `stg_orders`,
`assert_twin_orders_removed`, the grain tests of both facts, and the
relationships from both facts to `dim_date`.

What would happen:

- **A column added:** nothing. Every staging model lists its columns, so a new
  one is not selected until someone decides it should be.
- **A column renamed or dropped** (`order_date` → `ordered_at`): `stg_orders`
  fails to compile, and `dbt build` skips everything downstream. The ML table
  keeps yesterday's version instead of being rebuilt wrong.
- **A type changed** (`order_date` as text): `stg_orders` still builds, but the
  date arithmetic in `int_orders_deduplicated` fails. Same protection.
- **`payment_id` filled differently** (e.g. a new payment method with no card):
  this is the dangerous one, because nothing fails. The twin rule would group
  differently and **`assert_twin_orders_removed` is the only test that would
  notice**, and only for historical orders. Look at the count of `is_twin`
  first.
