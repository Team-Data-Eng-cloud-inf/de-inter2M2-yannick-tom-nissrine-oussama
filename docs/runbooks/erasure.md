# Runbook: erase one person

A customer asked to be erased. This runbook is for whoever handles it, who
did not build the platform. Work top to bottom. It was run once, for real, on
**2026-11-08** (section 7): every figure below comes from that run.

**What "erased" means here, honestly:** after steps 1 to 4 the person is gone
from silver and gold, the layers people read, within half an hour. They are
**not** gone from bronze, from `ytno_warehouse` (reloaded from bronze every
day), from three lesson 4 copies, nor from the backups that sections 5 and 6
list. Steps 5 and 6 say what removing them would take; we have not done it.

You need: the repository, the Python environment (`source ../.venv/Scripts/activate`),
Docker Desktop for dbt, and the person's `buyer_id` (the same value is their
`c_id`). **Never write the identifier into a file, an issue or a commit**: use
the SHA-256 that step 1 prints.

## 1. Find the person (about 2 minutes)

```bash
H=$(python -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" '<buyer_id>')
python governance/erasure.py trace  $H > governance/results/erasure-before-$(date +%F).txt
python governance/erasure.py bronze $H > governance/results/erasure-bronze-$(date +%F).txt
```

`trace` counts the person's rows in every place the identifier reaches, by
following it: `buyer_id` in orders, reviews and the clickstream; `c_id` in
`customer_shipping`; from there `address_id` into `shipping_details`; from the
orders, `order_id` into `order_items` and gold. The places, and why each one
holds the person:

| Layer | Place | Holds |
|---|---|---|
| bronze | `bronze/postgres/{orders, order_items, review, customer_shipping, shipping_details}/…` | every row as landed, Parquet |
| bronze | `bronze/legacy_csv/…` | the same tables from the export, plus `customer` (name, email, phone) and `buyer`, never loaded into BigQuery |
| bronze | `bronze/clickstream/event_date=…/` | their browsing events (`buyer_id`, `session_id`) |
| warehouse | `orders`, `order_items`, `review`, `customer_shipping`, `shipping_details` | bronze, reloaded every day by `load_warehouse` |
| warehouse | `orders_p`, `orders_pd`, `review_c` | lesson 4 tuning copies, never refreshed |
| warehouse | `ext_clickstream` | an external table: reads bronze directly |
| silver | `stg_orders`, `int_orders_deduplicated` | `buyer_id`, `payment_id` |
| silver | `stg_review` | their review text |
| silver | `stg_customer_shipping`, `stg_shipping_details`, `int_buyer_country` | their addresses, their country |
| gold | `fct_order_items`, `fct_daily_demand` | their order lines, **with no person column**: only the country |

## 2. Record the request (1 minute)

```bash
python governance/erasure.py request '<buyer_id>'
```

This adds one line to [`erasure_requests.sql`](../../transform/models/staging/erasure_requests.sql):
the hash and today's date, never the identifier. Commit it through a pull
request: the list is the register of requests, and git history dates each one.

## 3. Silver and gold: rebuild (1 minute)

```bash
bash transform/dbt.sh build
```

What this rebuilds, because five staging models read the erasure list:

| Model | What happens to the person |
|---|---|
| `stg_orders` | orders **kept** (they are revenue, and needed for accounting), `buyer_id` and `payment_id` set to NULL, `buyer_erased = true` |
| `stg_review`, `stg_product_reviews` | their reviews dropped: their own words |
| `stg_customer_shipping`, `stg_shipping_details` | their addresses dropped |
| `int_orders_deduplicated`, `int_buyer_country`, then every gold model | rebuilt from the above: their orders lose their country (`ZZ`, unknown) |

The `not_null` test on `stg_orders.buyer_id` skips erased rows
(`where: not buyer_erased`); every other test runs unchanged. The scheduled
pipeline does the same from its next run, because the DAG mounts `models/`.

## 4. Prove it (1 minute)

```bash
python governance/erasure.py trace $H > governance/results/erasure-after-$(date +%F).txt
```

Done when every **silver** line reads 0, and gold shows their order lines with
country `ZZ`. Attach the before and after files to the pull request of step 2:
that pair, with the commit, is the proof. It shows where the person was, that
they are gone from what people read, and, line by line, where they still are.

## 5. Bronze: not automated (estimated half a day)

What stops us is not "bronze is immutable". It is four specific things:

1. **Nobody holds the right.** Members are `objectCreator` on the bucket:
   create, never overwrite or delete (infra/iam.md). Replacing an object
   needs `objectAdmin` on the bucket, granted for the duration by the bucket's
   owner, through a reviewed Terraform change.
2. **Each file must be rewritten, not edited.** For each prefix that
   `erasure.py bronze` printed (6 for the test person, plus the legacy export):
   download every Parquet file of the prefix, drop the person's rows with
   pandas, check the row count fell by exactly theirs, upload under the same
   name, check. About 15 minutes a prefix by hand: two to three hours for one
   person, and a script we have not written.
3. **The source would bring them back.** Bronze is fed by the company's
   PostgreSQL. Incremental tables only read rows above the cursor, so old rows
   are not re-read, but a new order by the same person would arrive. The
   erasure must also be done in the source system, which is not ours: the
   request goes to the shop's team.
4. **`ytno_warehouse` follows bronze.** Until bronze is rewritten, every daily
   load puts the person back into the warehouse. Silver and gold stay clean
   because the filter is in staging, not in the warehouse.

Until then, the lesson 4 copies (`orders_p`, `orders_pd`, `review_c`) can
simply be dropped: nothing reads them (docs/costs.md, ledger). Dropping them is
a decision for the transformation owner; it is not done yet.

## 6. The copies that survive a successful erasure

Neither is a mistake: both are durability features we chose.

| Copy | How long | Our setting | What we would do |
|---|---|---|---|
| **Cloud Storage soft delete** | 7 days after an object is replaced | `soft_delete_policy` 604,800 s (main.tf, L02) | Nothing: it expires on its own. Shortening it trades protection against accidental deletes for faster erasure |
| **BigQuery time travel** on silver and gold tables | 7 days, then 7 days of fail-safe that only Google can read | default (we never set `max_time_travel_hours`) | Set `max_time_travel_hours = 48` on the datasets in Terraform: 2 days instead of 7 of a readable old version. Fail-safe cannot be shortened |

Also outside the platform: the local PostgreSQL and Kafka of each member's
laptop (the company stack), and the `legacy_csv.tar.gz` export on our laptops.

## 7. The test run, 2026-11-08

One real buyer, chosen by `erasure.py pick` (present in orders, reviews and
addresses), sha256 `00002742bb1896787df323b0348220b80e1217cd7368a0b5167fba26dfe7faae`.

| Place | Before | After |
|---|---:|---:|
| warehouse: orders / order_items / review | 2 / 2 / 1 | 2 / 2 / 1 |
| warehouse: customer_shipping / shipping_details | 3 / 3 | 3 / 3 |
| warehouse, lesson 4 copies: orders_p / orders_pd / review_c | 2 / 2 / 1 | 2 / 2 / 1 |
| bronze clickstream, via `ext_clickstream` | 4 | 4 |
| **silver**: stg_orders (by buyer) / int_orders_deduplicated | 2 / 2 | **0 / 0** |
| silver: their orders, by order_id | 2 | 2 (kept, unlinked) |
| **silver**: stg_review / stg_customer_shipping / stg_shipping_details / int_buyer_country | 1 / 3 / 3 / 1 | **0 / 0 / 0 / 0** |
| gold: their order lines / their country | 1 / DE | 1 / **ZZ** |

Two orders and one order line in gold: the second order was the source's twin
of the first, removed by the twin rule as it should be. `dbt build`:
`PASS=74 WARN=1 ERROR=0` in 28 s. Total time, steps 1 to 4: about 5 minutes.

Bronze objects that still hold the person
([`erasure-bronze`](../../governance/results/erasure-bronze-2026-11-08.txt)):
`postgres/orders/order_month=2025-11/`, `postgres/order_items/order_month=2025-11/`,
`postgres/review/ingest_date=2026-11-01/`, `postgres/customer_shipping/ingest_date=2026-11-01/`,
`postgres/shipping_details/ingest_date=2026-11-01/`, `clickstream/event_date=2026-10-02/`,
and the legacy export. **Not rewritten**: section 5.

**What did not work, or is not done:** bronze and the warehouse (section 5);
the lesson 4 copies, still there; the person's past versions in time travel
until 2026-11-15; and the request was not sent to the source system.
