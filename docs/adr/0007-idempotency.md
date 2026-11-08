# ADR-0007: Make reruns safe by replacing the warehouse from bronze, and by saving every position only after the write

- **Status:** accepted
- **Date:** 2026-11-06
- **Author:** Oussama Oubenal
- **Lesson:** L07

## Context

From lesson 7 the pipeline runs without anyone at the keyboard: the DAG
`ytno_daily` (`orchestration/dags/ytno_daily.py`) runs every day
`[ingest_postgres, ingest_clickstream] >> load_warehouse >> dbt_silver >>
dbt_gold`, with two retries on the ingestion and load tasks. A task can therefore run twice for the same interval in
three ways: a retry after a crash, someone clicking **Clear** at 3am, or a
back-fill. This decision is what happens when it does.

The facts that constrain it:

| Fact | Source |
|---|---|
| Bronze is create-only: group members hold `objectCreator`, so nothing in the bucket can be overwritten or deleted by the pipeline | [infra/iam.md](../../infra/iam.md) |
| The ingestion scripts are at least once: data first, position after ([ADR-0003](0003-ingestion-modes.md)) | `ingestion/_bronze.py`, `consume_clickstream.py` |
| BigQuery does not enforce primary keys, so a key is not a mechanism we can lean on | lesson 4 |
| The connector reads "every row after the cursor", not "the rows of day X" | `ingestion/extract_orders.py` |
| Each laptop runs its own copy of the shop: the same `order_id` holds different orders on two machines | measured 2026-11-06: no Kafka group, different orders after 223711 |

## Options considered

| Option | Works when | Breaks when |
|---|---|---|
| Delete, then insert, by partition | the interval maps to one partition | the connector is cursor-based, not interval-based: there is no "partition of the run" to delete; and bronze cannot be deleted from |
| `MERGE` on a business key | the key is trusted | `order_items` has known duplicates and twins that silver removes; a MERGE in the load would duplicate silver's logic |
| **Write the table again from its source (`--replace`)** | the source is complete and small enough to reload | the reload grows with bronze (today 0.1 GiB, ~2 min) |
| Accept duplicates | never, alone | the revenue doubles (lesson 4) |

## Criteria

- **Same rows after two runs as after one**, checked by counting, not claimed.
- **No logic duplicated** between the load and silver.
- **Nothing to delete in bronze**, because we cannot.

## Decision

One mechanism per writing task:

| Task | Writes | Mechanism | Alternative rejected |
|---|---|---|---|
| `ingest_postgres` | new Parquet files in `bronze/postgres/` | Cursor file saved after every upload; file names never repeat and cannot overwrite (`if_generation_match=0`). A rerun may land a batch twice: bronze is at least once **by design**, silver deduplicates on each table's key | Delete-insert: impossible on a create-only bucket |
| `ingest_clickstream` | new Parquet files in `bronze/clickstream/` | Kafka offset committed after the write; silver deduplicates on (`event_id`, `emitted_at`) | Commit before write: loses a batch on crash |
| `load_warehouse` | the 7 tables of `ytno_warehouse` | `bq load --replace` (WRITE_TRUNCATE) from all of bronze | MERGE on a key: silver's job |
| `dbt_silver`, `dbt_gold` | silver views, gold tables | dbt's `CREATE OR REPLACE` on every model; gold only after every silver test passed | — |

So the rule is: **bronze may hold duplicates, everything after it is rebuilt
whole from bronze on every run.** Exactly once is achieved at the warehouse,
not at ingestion.

Evidence (2026-11-06, [orchestration](../orchestration.md)):

- A row inserted by hand into `ytno_warehouse.order_items` (`POISON0001`,
  410,425 rows) was gone after one `load_warehouse` (410,424): the table is
  whatever bronze holds, nothing more.
- Cursors seeded from bronze's highest keys, then one run: 2,952 new orders
  after `order_id` 223711, and `orders` went from 223,665 to exactly 226,617.

## Consequences

**Easier**

- Any task can be cleared and re-run; the runbook's answer to "is it safe to
  re-run?" is yes for all four ([failed-run](../runbooks/failed-run.md)).
- A bad row that reaches the warehouse (but not bronze) is removed by the next
  load, with no `DELETE` written by anyone.

**Harder**

- The load reads all of bronze every day; it grows with bronze, not with the
  day. Watch it in lesson 9 (cost) and switch to loading only the run's new
  files when it passes a few minutes.
- `product` is a full refresh: every run adds a full copy of the catalogue to
  bronze (42,858 rows per run; 171,432 rows after four runs). Silver keeps
  the latest.
- A back-fill does not re-read the past: the connector reads after its
  cursor, whatever the run's `data_interval_start` (passed to every task as
  `RUN_DAY`, unused so far).

**The one I am least sure about: two runs at the same time.** Both
`ingest_postgres` read the same cursor and land the same rows; nothing locks
the cursor file. Silver removes the duplicates, but bronze grows twice. The
DAG relies on Airflow running one run at a time; back-fills must use
`--max-active-runs 1`.

**What would make us change it**

- Bronze reload over ~5 minutes: load only the files of the run.
- A need for exact daily partitions (re-run "the 4th of November"): make the
  connector read `RUN_DAY`, then delete-insert that day in the warehouse.
- More than one machine writing bronze: one scheduler only, or one source
  database for everyone.
