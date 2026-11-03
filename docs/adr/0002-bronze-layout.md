# ADR-0002: Store bronze as Snappy Parquet, partitioned by month for orders and by export date for everything else

- **Status:** accepted
- **Date:** 2026-11-01
- **Author:** Yannick Martini
- **Lesson:** L02

## Context

[ADR-0001](0001-target-architecture.md) put bronze in a Cloud Storage bucket.
This decision fixes how files are laid out in it: file format, compression and
partition key. Three pipelines will write into this layout from lesson 3, so it
is expensive to change later.

The facts, with where each comes from:

| Fact | Figure | Source |
|---|---|---|
| Export size | 27 tables, 206,290,602 bytes of CSV | `legacy_csv.tar.gz`, measured 2026-11-01 |
| Largest time-based tables | `order_items` 408,560 rows (10.4 MB CSV), `orders` 222,644 rows (13.3 MB), `payment` 222,644 rows (15.0 MB) | same |
| Time span | 1,096 days, 2023-09-15 to 2026-09-14 (37 calendar months) | `orders.order_date` |
| How the data is filtered | By date: daily demand per day (ML team), revenue per day and month (analysts) | [data flows](../data-flows.md), [star schema](../model/star-daily-demand.md) |
| Growth | ~200 orders per simulated day, clock ×15: ~3,000 orders per real day | company README |
| Other tables | Customers, products, addresses, reviews: reference data with no business date, read whole | export |

The promise bronze makes, from the layer table in
[architecture](../architecture.md): what arrived is kept unchanged.

## Options considered

**File format**

| Option | For | Against |
|---|---|---|
| CSV, as exported | No conversion; byte-identical to the source | 3× larger for `order_items` (10.4 MB vs 3.5 MB); no schema, so every reader re-guesses types, and pandas' default guess already drops the phones' leading zero; no column pruning |
| **Parquet, Snappy** | Columnar, compressed, schema stored in the file, read natively by BigQuery external tables and pandas | A conversion step that must not alter values |

**Partition key** for `orders`, `order_items` and `payment`

| Option | For | Against |
|---|---|---|
| None (one file per table) | Fewest objects | Every date filter reads the whole table; every daily load from lesson 3 would rewrite or sit beside one big file |
| Day (`dt=YYYY-MM-DD`) | Matches the daily grain of the main queries | 1,966 objects for `order_items` alone, 13 KB on average |
| Day and product (`dt`, `p_id`) | Prunes per product | 8,649 objects for a single month |
| **Month (`order_month=YYYY-MM`)** | 37 objects of ~150 KB; date filters still prune | A one-day query reads a whole month |
| Export date only (`ingest_date`) | Records *when* data arrived | Useless for date filters: every query on order dates reads every export |

## Criteria and evidence

All figures are our own measurements: exercise 1 of lesson 2
(`order_items`, August 2026 in BigQuery), and the full load of 2026-11-01.

**Format**

| Measure | CSV | Parquet Snappy | Ratio |
|---|---:|---:|---:|
| `order_items`, one file (exercise 1) | 10.4 MB | 3.5 MB | 0.34 |
| Whole export, 27 tables (full load) | 206,290,602 B | 107,656,933 B | 0.52 |

The ratio is worse on the whole export because free-text tables (`review`,
`product`) compress less than numeric ones.

**Partition key**

| Layout | Objects | Bytes stored | Query time | Bytes processed | Source |
|---|---:|---:|---:|---:|---|
| Day, one month | 31 | 372,214 | 404 ms | 17,056 | exercise 1, BigQuery |
| Day + product, one month | 8,649 | 32,662,322 | 1,029 ms | 17,056 | exercise 1, BigQuery |
| Day, full history | 1,966 | 26,355,210 | 44.6 s full read | — | full load, pandas on a laptop |
| **Month, full history** | **37** | **5,434,572** | **1.0 s full read** | — | full load, pandas on a laptop |

What the numbers say:

- **Pruning was never the problem.** Day and day + product scanned the same
  17,056 bytes. Finer keys bought no reduction in bytes processed, only more
  objects.
- **Objects are the cost.** Each Parquet file carries a footer and schema of
  a few KB. At 13 KB a file, the day layout stores the same 408,560 rows in
  4.8× the bytes of the month layout, and day + product reached 87×.
- **Small files are slow to open.** +154 % query time for day + product in
  BigQuery. Reading the full history from 1,966 files took 44 s against 1 s
  from 37 files; that laptop figure is inflated by a synced folder, so only the
  ratio is meaningful, not the seconds.
- **Writes are billed per object.** In exercise 1, uploading the 8,649 objects
  cost about $0.043 in Class A operations: 48× a month of storage for the
  whole dataset.

Our rule from exercise 1: add a partition key only if queries filter on it
**and** each partition stays large. A month of `order_items` is ~150 KB, still
small, but a day is ~13 KB, which fails the second half.

**Compression codec:** we did not measure alternatives. Snappy is Parquet's
default, fast to write and read, and supported everywhere; Zstandard would
probably be smaller. At $0.002 a month for the whole bronze layer (see
[costs](../costs.md)), storage size does not justify a change yet.

## Decision

- **Format:** Parquet, Snappy compression, every column stored as text exactly
  as exported.
- **Partition key:**
  - `orders` and `order_items`: `order_month=YYYY-MM`, from `orders.order_date`
    (an order line takes the month of its order);
  - `payment`: `created_month=YYYY-MM`, from `created_at`;
  - every other table: `ingest_date=YYYY-MM-DD`, one snapshot per export.
- **Paths:** `bronze/legacy_csv/<table>/<key>=<value>/part-<ingest_date>-0.parquet`.
  The export date is in every file name, so a new export never overwrites an
  older one.
- **What "unchanged" means:** no type inference, no NA conversion, no
  deduplication, no dropped rows (the script checks the counts), the pandas
  index column `Unnamed: 0` kept. One exception at the boundary: `customer.pwd`,
  `payment_details.card_no` and `payment_details.cvv` are never written,
  because a secret that reaches bronze stays in it.

Implemented by [`ingestion/legacy_to_bronze.py`](../../ingestion/legacy_to_bronze.py).

## Consequences

**Cheap**

- Any query or load filtered on a month or more reads only those months.
- Storage and write operations: 135 objects, ~0.1 GiB for the whole export.
- Re-running silver from scratch: bronze holds every value as exported.
- Re-running an upload: file names never repeat and group members cannot
  overwrite, so a second pass with `gcloud storage cp -n` only adds what is
  missing. Tested on 2026-11-01: a dropped connection stopped the first upload
  part-way, the second pass completed it, and the bucket holds exactly the
  135 objects and 107,656,933 bytes of the load manifest.

**Awkward**

- A one-day query on `orders` reads a whole month: ~30× more than needed,
  ~150 KB today.
- `order_items` has no date: placing a line in its partition needs a lookup in
  `orders`. A line whose order is missing stops the load rather than landing in
  the wrong place.
- Everything is text. Silver must type every column, and a reader who skips
  silver gets strings.
- Snapshot tables are copied whole at every export: storage grows with the
  number of exports, not with the data.

**What would force us to rewrite it**

- **Daily incremental loads (lesson 3)** will add one small file per day inside
  each month: the small-file problem comes back through appends. If a month
  holds more than about 30 files, we compact it, or switch to day partitions
  once a day of data reaches several MB.
- **Volume ×100:** a month of `order_items` would be ~15 MB, a healthy file
  size, and a day ~0.5 MB. Month stays right; day would only start to make
  sense well beyond that.
- **Queries filtering mainly on something other than date** (a product, a
  country): a clustering column in the warehouse (lesson 4), not a second
  partition key here.
