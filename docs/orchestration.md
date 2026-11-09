# Orchestration

How the pipeline runs without anyone at the keyboard (lesson 7), and the
proof that it can also fail without anyone noticing too late. The DAG:
[`orchestration/dags/ytno_daily.py`](../orchestration/dags/ytno_daily.py).
How to set it up: [`orchestration/README.md`](../orchestration/README.md).
When it fails: [failed-run runbook](runbooks/failed-run.md). Why reruns are
safe: [ADR-0007](adr/0007-idempotency.md).

All figures below were measured on 2026-11-06 on the scheduler machine
(Airflow 3.3.2, Docker Desktop, Windows 11). Times are UTC.

## 1. The DAG

```
ingest_postgres ──┐
                  ├──> load_warehouse ──> dbt_silver ──> dbt_gold
ingest_clickstream┘
```

Until the third fire drill (section 4) the last two were one task,
`dbt_build`; the tables below keep that name where it is what ran.

| Task | Image | Does | Duration (typical run) |
|---|---|---|---|
| `ingest_postgres` | `ytno-ingestion:2026-11-02-d5b428a` | `sync_postgres.py`: the 7 streams of `connection.yaml` into `bronze/postgres/` | ~1 min |
| `ingest_clickstream` | same | `consume_clickstream.py --max-seconds 300 --flush-seconds 60`: Kafka into `bronze/clickstream/`, invalid events to `bronze/_dlq/` | 5 min (bounded) |
| `load_warehouse` | `google/cloud-sdk:slim` | `bq load --replace` of the 7 bronze prefixes into `ytno_warehouse`, then a row count per table in the log; since lesson 10, re-applies the policy tags of `governance/schemas/*.json` (mounted read-only) and fails if none came back ([governance](governance.md)) | ~2 min |
| `dbt_silver` | `ytno-dbt:2026-11-02-d5b428a`, with `transform/models` and `transform/tests` mounted from the repository | `dbt build` of the bronze sources, staging and intermediate models: 44 nodes, views (three tables since lesson 9) in `ytno_silver` and their tests | ~45 s |
| `dbt_gold` | same | `dbt build` of the marts: 30 nodes, tables in `ytno_gold` and their tests. Runs only if `dbt_silver` succeeded | ~45 s |

- **Schedule:** `@daily`, `catchup=False`, from 2026-11-01.
- **Period:** every task gets `RUN_DAY`, the run's `data_interval_start`
  (or, for a run triggered without a logical date, the moment it was created:
  the bare template failed to render on such a run on 2026-11-06). The
  ingestion scripts do not use it yet: they read after their cursor (section 5).
- **The DAG file is structure only:** no pandas, no query at import time.
- **Secrets:** the database password and the Discord webhook are Airflow
  Variables (`pg_password`, `discord_webhook`), never in this repository.
- **One writer:** each laptop runs its own copy of the shop, with different
  orders under the same `order_id` (the Kafka group did not exist on this
  machine; its orders after 223711 are not Yannick's). From lesson 7 on, only
  the scheduler machine writes bronze.

First runs, with the cursors seeded from the highest key already in bronze
(orders 223711, order_items 223712, review 207322, addresses 200001):

| Run | `ingest_postgres` | `ingest_clickstream` | `ytno_warehouse` after `load_warehouse` | `dbt_build` |
|---|---|---|---|---|
| 10:57 | 2,952 orders, 5,517 lines after the cursors; 0 elsewhere; product 42,858 (full refresh) | — | orders 223,665 → **226,617**; order_items 410,424 → **415,941**; product 171,432 (4 copies) | PASS=72 WARN=1 ERROR=0 |
| 11:23 | — | 19,491 events in 24 batches, 43 files, **0 to the DLQ**; group created on this Kafka, read from the earliest retained event | — | — |

Without the seeded cursors the first run would have re-landed the whole
history: about 1.1 M duplicate rows ([failure modes](ingestion-failure-modes.md)).

## 2. Why running a task twice is safe

| Task | What it writes | Why running it twice is safe |
|---|---|---|
| `ingest_postgres` | New Parquet files under `bronze/postgres/<table>/` | Cursor (`C:\de\l07\state\ingestion\<table>.json`, mounted into the container) saved **after** every upload; file names carry the run time and uploads use `if_generation_match=0`, so nothing is overwritten. A crash between the two re-lands one batch: **duplicates in bronze, by design**, removed by silver on each table's key (`qualify row_number()` in every staging model) |
| `ingest_clickstream` | New Parquet files under `bronze/clickstream/` and `bronze/_dlq/clickstream/` | Kafka offset of the group `ytno-bronze-clickstream` committed **after** the write. A crash re-delivers one batch; silver deduplicates on (`event_id`, `emitted_at`) |
| `load_warehouse` | The 7 tables of `ytno_warehouse` | `bq load --replace` (WRITE_TRUNCATE) from **all** of bronze: the table becomes what bronze holds. Proof: `POISON0001`, a row inserted by hand into `order_items` (410,425 rows), was gone after one run (410,424) |
| `dbt_silver` | Views in `ytno_silver` | `CREATE OR REPLACE VIEW` on every staging and intermediate model ([ADR-0005](adr/0005-materialisations.md)) |
| `dbt_gold` | Tables in `ytno_gold` | `CREATE OR REPLACE TABLE` on every mart, rebuilt whole from silver |

Not a mechanism, an assumption: **one run at a time.** Two concurrent runs
read the same cursor and land the same rows twice. Back-fills use
`--max-active-runs 1`.

## 3. Retries and the alert

- **Retries:** 2, five minutes apart, on every task except `dbt_silver` and
  `dbt_gold` (`retries=0`: a failed data test fails the same way five minutes later, see
  section 4; dbt already retries a failed BigQuery job itself, `job_retries: 1`).
- **Alert:** `on_failure_callback`, so it fires once, when a task has failed
  for the last time. Not `on_retry_callback`, which would fire on every
  attempt.
- **Where it lands:** the Discord server **ytno-pipeline** (webhook in the
  Variable `discord_webhook`), and always a line in
  `C:\de\l07\logs\alerts\failures.log`, in case Discord is down.
- **Who sees it:** Oussama Oubenal, who owns the scheduler; the other members
  are invited to the server. **What they do:** open the
  [runbook](runbooks/failed-run.md) and follow it from step 1.

**Fire drill, 12:03.** `pg_password` set to a wrong value, DAG triggered.

| Time | What happened |
|---|---|
| 12:03:15 | Run starts; both ingestions start |
| 12:03 → 12:15 | `ingest_postgres` fails 3 times (6 connection attempts each, then 5 min wait). **No alert during the retries** |
| 12:15:09 | One Discord message, `ytno_daily / ingest_postgres failed after 3 tries`, and one line in `failures.log` ([screenshot](img/l07-discord-alert.png)) |
| — | `load_warehouse` and `dbt_build`: **upstream_failed**, nothing reached the warehouse. `ingest_clickstream`: success, it does not need the database |

Password restored, task cleared with its downstream tasks: run green. Time
from failure to a person knowing: **12 minutes**, all of it retries. The
alert's error text is generic (`Docker container failed: {'StatusCode': 1}`):
the cause (password refused) is only in the task log, which is why the
runbook's first step is to open it.

## 4. The quality gate, and whether it stops the pipeline

The gate is `dbt build`: each model is built, then its tests run, and a failed
test skips everything downstream of the model it belongs to.

**Drill 1: an alarm, not a lock.** A poison row designed against the
`relationships` test on the marts: an order line for product `POISON0002`,
which is not in the catalogue, on order 1, which exists.

Where to put it: bronze in the bucket is create-only for group members, so a
poison file there could never be deleted. The row went into
`ytno_warehouse.order_items`, which dbt reads as its source `bronze`; the next
`load_warehouse` removes it with no `DELETE` (section 2). Only `dbt_build` was
cleared, so that the load would not erase the row first.

| | Result |
|---|---|
| Tests that failed | `relationships_fct_order_items_p_id__p_id__ref_dim_product_` and `relationships_fct_daily_demand_p_id__p_id__ref_dim_product_`; `PASS=70 WARN=1 ERROR=2 SKIP=0` |
| Run | red; 4 attempts failed the same way (14:16 to 14:39), the alert came at 14:39:10, **23 minutes** after the first failure ([screenshot](img/l07-poison-alert.png); "7 tries" counts every attempt of that run since 12:03, clears included) |
| Did the bad row reach the marts? | **Yes**: `POISON0002` in `fct_order_items` (1 row) and `fct_daily_demand` (1 row) |

Why: those tests are **on** the marts. dbt replaces `fct_order_items`, then
tests it; the test fails, but the table is already replaced and there is
nothing downstream left to skip. A consumer reading gold sees the bad row.
And the retries only delayed the alert: a wrong row does not fix itself in
five minutes.

**Fix, attempt 1 (did not lock).** A singular test,
`tests/assert_order_lines_have_a_product.sql`, joining `stg_order_items` to
`stg_product`. With `POISON0003` (15:43): it failed first (`29 of 74 FAIL 1`),
but `SKIP=0`, and the marts went from 212,495 to 212,497 rows with the poison
row in both. A singular test reads two models and belongs to neither, so its
failure skips nothing. Removed.

**Fix, attempt 2 (did not lock either).** The same check declared on the
model: a `relationships` test on `stg_order_items.p_id` to `stg_product`, in
`transform/models/staging/_staging.yml`. With `POISON0004` (16:06): it failed
(`29 of 74 FAIL 1 relationships_stg_order_items_p_id__p_id__ref_stg_product_`),
still `SKIP=0`, marts 213,140 → 213,142 rows with the poison row. A
relationships test reads two models (`stg_order_items` and `stg_product`), and
dbt does not skip downstream models when such a test fails. The test stays: it
is the one the real fix relies on.

**Fix, attempt 3: let Airflow hold the lock.** `dbt_build` split in two
tasks, `dbt_silver` (`dbt build --select source:bronze path:models/staging
path:models/intermediate`, 44 nodes) then `dbt_gold` (`dbt build --select
path:models/marts`, 30 nodes: the same 74 as before). `dbt_gold` keeps the
default trigger rule, so it only runs when every silver test passed. Both
have `retries=0`.

**Drill 3, with `POISON0005` (16:21:43):**

| | Before (clean run, 16:19) | After the poison row |
|---|---|---|
| `dbt_silver` | PASS=43 WARN=1 ERROR=0 | **failed**: `34 of 44 FAIL 1 relationships_stg_order_items_p_id__p_id__ref_stg_product_` |
| `dbt_gold` | PASS=30 ERROR=0 | **upstream_failed**: not run |
| `fct_order_items` | 213,221 rows, 0 poison, last modified 16:19:07 | **213,221 rows, 0 poison, last modified 16:19:07** |
| `fct_daily_demand` | 212,286 rows, 0 poison, 16:19:13 | **212,286 rows, 0 poison, 16:19:13** |
| Alert | — | Discord and `failures.log` at 16:22:30, **47 s** after the row was inserted |

Gold was not touched: a lock, not an alarm. Silver is made of views, so
`stg_order_items` showed the poison row while it was in the warehouse; nobody
reads silver but gold and engineers. Clearing `load_warehouse` with its
downstream tasks reloaded `order_items` from bronze (poison gone: 0 rows),
and the run went green.

| Drill | Gate | Alert after the first failure | Bad row in gold? |
|---|---|---|---|
| 1 · `POISON0002` | one `dbt build`, tests on the marts, 2 retries | 23 min | **yes** |
| 2 · `POISON0003`, `POISON0004` | + a test on silver (singular, then on the model) | 2 s | **yes** |
| 3 · `POISON0005` | silver and gold in two tasks | 2 s | **no** |

## 5. Back-fill

**Range:** the logical days 2026-11-04 and 2026-11-05, which the DAG never
ran (`catchup=False`), one run at a time (`--max-active-runs 1`).

**Prediction, written before the dry run (the back-fill started at
16:30:01).** State just before:
`ytno_warehouse.orders` 227,472, `order_items` 417,507, `product` 342,864;
`fct_daily_demand` has **0 rows** for 2026-11-04 and 2026-11-05, and its
latest `order_date` is 2026-10-03 (the shop runs on its own simulated
calendar). Last ingestion 16:10:42; the shop creates about 2.7 orders a
minute (371 orders from 13:34 to 15:56, 39 from 15:56 to 16:10).

| | Predicted | Why |
|---|---|---|
| Runs created by the dry run | 2 (2026-11-04, 2026-11-05) | one per day of the range |
| `product` | +85,716 → 428,580 | full refresh: one full copy (42,858) per run, whatever the day |
| `orders` | +~80 → ~227,550 | the connector reads **after its cursor**, not "the 4th of November": run 1 lands the orders since 16:10, run 2 only those created during run 1 |
| `fct_daily_demand` rows for 2026-11-04 and 05 | **still 0** | nothing in the source is dated in November: a back-fill of these days re-reads nothing from them |

**What ran:**

```bash
airflow backfill create --dag-id ytno_daily --from-date 2026-11-04 --to-date 2026-11-05 --max-active-runs 1 --dry-run
airflow backfill create --dag-id ytno_daily --from-date 2026-11-04 --to-date 2026-11-05 --max-active-runs 1
```

The dry run listed `2026-11-04 00:00` and `2026-11-05 00:00`. The real one ran
them one after the other, 16:30 to 16:48, both green.

| Run | `ingest_postgres` | `ingest_clickstream` | `ytno_warehouse` after the load | dbt |
|---|---|---|---|---|
| 2026-11-04 (16:30) | 52 orders, 92 lines after the cursor; product 42,858 | 719 events, 0 to the DLQ | orders 227,524 · order_items 417,599 · product 385,722 | silver PASS=43, gold PASS=30 |
| 2026-11-05 (16:38) | 21 orders, 43 lines; product 42,858 | 274 events, 0 to the DLQ | orders 227,545 · order_items 417,642 · product 428,580 | silver PASS=43, gold PASS=30 |

**Prediction against the real numbers:**

| | Predicted | Actual | |
|---|---|---|---|
| Runs | 2 | 2 | ✓ |
| `product` | 428,580 | **428,580** | ✓ exactly |
| `orders` | ~227,550 (+~80) | **227,545 (+73)** | ✓ within the shop's rate |
| `fct_daily_demand` rows for 2026-11-04 and 05 | 0 | **0** | ✓ |

What the numbers say:

- **The back-fill re-ran the pipeline twice, it did not go back in time.**
  Run "2026-11-04" read the orders created since 16:10 on 2026-11-06, and run
  "2026-11-05" the 21 created during the first one. The `RUN_DAY` each task
  received (`2026-11-04`, `2026-11-05`) changed nothing, because no script
  reads it.
- **The source has no November.** Gold's latest `order_date` moved from
  2026-10-03 to 2026-10-04 during the back-fill: the shop's simulated calendar
  runs about a month behind the real one. A back-fill "of the 4th of
  November" can only ever be a back-fill of the pipeline, not of the data.
- **It was safe, and it cost one thing:** no duplicate reached gold (every
  test passed), but bronze holds two more full copies of the catalogue
  (+85,716 rows in `product`), exactly as predicted.
- **To make a real back-fill possible**, the connector would have to read the
  rows of `RUN_DAY` instead of the rows after its cursor, and the load would
  replace that day only. That is what "what would make us change it" in
  [ADR-0007](adr/0007-idempotency.md) means.

## 6. What is not handled yet

- **The scheduler is one laptop.** Off or asleep, nothing runs; Kafka keeps
  events for 168 h or 256 MB, after which unread clicks are lost. Lesson 8
  declares the infrastructure; a machine that is always on is the next step.
- **The jobs run as a person** (`gcloud auth application-default login`):
  when the sign-in expires, every task fails (seen twice this week). A service
  account is not available to us in this project (`infra/iam.md`).
- **The load reads all of bronze every day** (~2 minutes today); it grows with
  bronze, not with the day.
- **The connector ignores the run's period** (section 5).
