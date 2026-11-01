# Warehouse tuning

Lesson 4: bronze made queryable in BigQuery, made cheap, and capped.

- **Dataset:** `data-engineering-i2.ytno_warehouse`, `europe-west1`, labelled
  `team=ytno, layer=warehouse`.
- **Built and measured by** [`warehouse/l04_build.py`](../warehouse/l04_build.py)
  on 2026-11-01; raw numbers in
  [`warehouse/results/l04_results.json`](../warehouse/results/l04_results.json).
- **How every number below was measured:** the query cache was **off**
  (`use_query_cache=False` on every job; every job reports `cache_hit: false`),
  and we record **bytes processed**, not bytes billed. Billed bytes are rounded
  up to at least 10 MiB per table read, so almost every query here bills
  10,485,760 bytes whatever it does; processed bytes are what tuning changes.
- **Elapsed times** are given but are not evidence: they are 100–400 ms and
  move by more than that between runs.

## 1. What we loaded, and what we left in the bucket

**Loaded as native tables** (from `bronze/postgres/`, the typed path; the
working set lessons 4 and 5 query):

| Table | Rows | Bytes | Why native |
|---|---:|---:|---|
| `orders` | 223,558 | 21,685,854 | Filtered by date in every question |
| `order_items` | 410,108 | 31,900,617 | Joined and aggregated in every question |
| `review` | 111,322 | 32,514,662 | Read by the rating questions and by silver |
| `product_reviews` | 111,322 | 6,901,964 | Link between the two above |
| `product` | 85,716 | 34,372,798 | Dimension; holds **two snapshots** (two connector runs, `ingest_date`) |
| `customer_shipping` | 200,001 | 16,600,117 | Gives the buyer's country (lesson 5) |
| `shipping_details` | 200,001 | 25,684,779 | Same |

**Left external or not loaded, on purpose:**

| Data | Where it stays | Why |
|---|---|---|
| Clickstream | external table `ext_clickstream` over `bronze/clickstream/` (3,175 rows on 2026-11-01) | Still small, read by nobody downstream yet, and it grows every minute: a native copy would be stale between loads. Load it when a model needs it |
| The other 20 legacy tables (`payment`, `shipment`, `customer`, …) | `bronze/legacy_csv/` only | No question needs them yet; `customer` and `payment_details` hold the most sensitive data, and not loading them is the simplest access control there is |

## 2. Tuning: one row per change, with what it bought

| Table | Change | Query | Bytes before | Bytes after | Ratio |
|---|---|---|---:|---:|---:|
| `orders` → `orders_p` | Partition by **month** of `order_date` | Orders and buyers in Q2 2026 | 8,496,044 | 654,362 | **13.0×** |
| `orders` → `orders_pd` | Partition by **day** of `order_date` | same | 8,496,044 | 654,362 | 13.0× (see below) |
| `orders` → `orders_p` | Cluster by `buyer_id` | Orders of one buyer (`AEMP3A7IKW37CMWFXNKXWW6HGJHA_1`, 230 orders) | 6,707,580 | 6,707,542 | **1.0×** |
| `order_items` → `order_items_p` | Add `order_date` from `orders`, partition by month, cluster by `p_id` | Units of one product (`B085BB7B1M`) in August 2026 | 15,059,952 | 277,004 | **54.4×** |
| `review` → `review_c` | Cluster by `buyer_id` | Reviews per rating | 890,576 | 890,576 | **1.0×** |

**What each row says**

- **Month partitions** cut a one-quarter question by 13×: it opens 3 of 37
  partitions.
- **Day partitions bought nothing more.** Same 654,362 bytes as month, because
  the question asks for whole months. They cost: **1,100 partitions of 19.7 KB
  on average** (month: 37 of 586 KB), and the same query took **633 slot-ms
  instead of 41** (412 ms vs 102 ms). The grain is too fine for this table.
- **Clustering `orders` on `buyer_id` bought nothing (1.0×).** A buyer's orders
  are spread over all 37 months, and each month partition is 0.35–0.98 MB, a
  single storage block: there is nothing inside a partition to skip. Clustering
  starts to pay on partitions far larger than ours.
- **`order_items_p` is the big win (54×)**, from three things at once: the
  date is on the line so no join with `orders` is needed, the month partition
  prunes 36 of 37 months, and clustering on `p_id` narrows inside the month.
  It is also smaller (17.5 MB vs 31.9 MB) because it carries only the five
  columns questions use.
- **Clustering `review` bought nothing (1.0×)**, and we expected it: the query
  groups by `rating` over the whole table and never filters on `buyer_id`.
  We keep the row because a tuning table with only wins is a table nobody tested.

## 3. The daily-demand materialised view, and whether it earns its place

```sql
CREATE MATERIALIZED VIEW ytno_warehouse.mv_daily_demand
PARTITION BY DATE_TRUNC(order_date, MONTH) CLUSTER BY p_id
OPTIONS (enable_refresh = true, refresh_interval_minutes = 60)
AS SELECT order_date, p_id, SUM(qty) AS units, COUNT(*) AS order_lines,
          SUM(qty * CAST(price_at_purchase AS NUMERIC)) AS revenue
FROM ytno_warehouse.order_items_p GROUP BY order_date, p_id
```

**The collapse ratio**, `order lines / distinct (product, grain)`, measured on
`order_items_p`:

| Grain | Rows in the view | Lines per row |
|---|---:|---:|
| product × **day** (the view we built) | 358,480 | **1.144** |
| product × ISO week | 225,772 | 1.816 |
| product × month | 165,989 | 2.471 |

At **1.14**, the daily view stores 358,480 rows to summarise 410,108: it is
nearly the size of what it summarises. 41,323 products sold over 1,100 days
means most products sell at most once on a given day, so there is almost
nothing to add up.

**We kept it anyway**, and this is what it costs and buys:

- **Costs:** a second copy of almost all of `order_items_p`, an automatic
  refresh every 60 minutes, and one more object to keep consistent.
- **Buys:** it is the exact shape the ML team asked for (product × day), and it
  serves the three questions below at 4.5× to 16× fewer bytes than the
  untuned tables. Most of that gain comes from partitioning and from reading
  four narrow columns, **not from aggregation**: at 1.14 lines per row,
  aggregation alone would save 13 %.
- **The honest test:** the same August question on `order_items_p` and on the
  view processed **exactly the same 242,172 bytes**. That is consistent with
  BigQuery's automatic rewrite of the base-table query onto the view, and in
  either case shows that the view saves nothing over a well-tuned base table
  at this grain.
- **What would make it earn its place:** a coarser grain. A weekly view
  (1.82 lines per row) or a monthly one (2.47) collapses for real, but the ML
  team asked for days. If the data grew so that several lines per product per
  day became the norm, the daily ratio would climb and the view would start
  paying for itself.

## 4. Three analytical questions, costed

Cost at **$7.50 per TiB** processed (on demand, `europe-west1`), from bytes
processed. Every cost rounds to $0.000; the ratio is what survives a change of
scale.

| Question | Variant | Bytes processed | Cost | Ratio |
|---|---|---:|---:|---:|
| **Q1** Revenue and units per month, 2026 to date | untuned: `order_items` ⋈ `orders` | 12,921,605 | $0.0000881 | |
| | tuned: `mv_daily_demand` | 2,357,024 | $0.0000161 | **5.5×** |
| **Q2** Top 20 products by units, last 90 days | untuned | 15,059,952 | $0.0001027 | |
| | tuned: `mv_daily_demand` | 918,176 | $0.0000063 | **16.4×** |
| **Q3** Average rating of August's 20 best sellers | untuned | 19,067,544 | $0.0001301 | |
| | tuned: view + `review_c` | 4,249,764 | $0.0000290 | **4.5×** |

Both variants return the same answers (first rows identical in the results
file: January 2026 = 28,012 units / €807,241.36; top product `B0BM4GX6TT`
with 352 units; `B085BB7B1M` rated 4.66 over 350 reviews).

Q3 gains least because `review` has no date to prune: the rating half of the
query reads the whole `rating` and `review_id` columns either way.

The SQL of each question is in `warehouse/l04_build.py` (`QUESTIONS`) and,
expanded, in the results file.

## 5. The cap: `maximum_bytes_billed`

**Where it is set**

| Where | Value | Why there |
|---|---|---|
| Every job from our scripts: the client's `default_query_job_config` in `warehouse/l04_build.py` | **1 GiB** (1,073,741,824) | One line covers every query the script runs, including ones added later |
| dbt (lesson 5): `maximum_bytes_billed` in the profile | **1 GiB** | Same ceiling for every model dbt builds |
| BigQuery console, ad hoc | per query, *Query settings → Advanced → Maximum bytes billed* | A person exploring is the most likely source of a careless query |

**Why 1 GiB:** our largest scan is 19 MB (Q3 untuned) and the whole working
set is 170 MB. 1 GiB is about 50× the largest legitimate query, so nothing
real trips it, and it caps one runaway query at $0.0073.

**Seen to trip.** The script runs `SELECT * FROM ytno_warehouse.review` under
a 10 MiB cap:

```
Query exceeded limit for bytes billed: 10485760. 33554432 or higher required.
reason: bytesBilledLimitExceeded
Location: europe-west1   Job ID: dc0a3545-ba06-444c-ba91-07de5b246d89
```

The query is refused before it runs and costs nothing. 33,554,432 bytes
(32 MiB) is the whole table rounded up to the MiB: `SELECT *` reads every
column, including the review text.

**What the cap does not do:** it stops one query, not a thousand cheap ones.
A loop that runs a 15 MB query every second stays under any per-query cap.
That is the budget alert's job (lesson 9).
