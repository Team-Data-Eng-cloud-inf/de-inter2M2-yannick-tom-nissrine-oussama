# Architecture

> Update this page at the end of every lesson. It is the diagram you present at
> the oral defence.

## Context

Albert's Marketplace is a European online marketplace for beauty products whose
only record of the business is an operational PostgreSQL database and a live
clickstream on Kafka. The ML team needs units sold per product, per country,
per day to forecast demand, and the analysts, who today query the shop's
database directly and work from a nightly CSV export, need one agreed figure
for revenue instead of one per report. Every known consumer is served by data
refreshed **daily**, so the platform is batch-first. The constraints are the
data itself, which is duplicated and dirty on purpose and holds plaintext
passwords and card numbers, and the fact that no analytical query may run
against the database that takes customers' orders.

## Target architecture

```mermaid
flowchart LR
  subgraph SRC["Sources: Albert's Marketplace"]
    PG[("PostgreSQL<br/>operational DB")]
    KF[["Kafka<br/>topic clickstream"]]
    CSV["Legacy CSV export<br/>one-off"]
  end

  subgraph ING["Ingestion · L03 · image ytno-ingestion (L06)"]
    EXT["Connector: sync_postgres.py + connection.yaml<br/>7 tables, incremental on identity keys<br/>product full refresh · pwd, card_no, cvv blocked"]
    HAND["Extractor: extract_orders.py<br/>order_id cursor, retries, creds from env"]
    CON["Consumer: consume_clickstream.py<br/>JSON Schema check · at least once"]
    ONE["One-off load: legacy_to_bronze.py"]
  end

  subgraph LAKE["gs://data-engineering-i2-ytno-bronze · europe-west1"]
    BRZ[("Bronze · Parquet Snappy<br/>legacy_csv/ · postgres/ · clickstream/<br/>orders, order_items: order_month=<br/>clickstream: event_date=<br/>others: ingest_date=")]
    DLQ[("bronze/_dlq/clickstream/<br/>rejected events + reason")]
    LC["Lifecycle on bronze/<br/>Nearline 30 d · Coldline 90 d · Archive 365 d"]
    ACL["Read + create: 4 group members<br/>Admin: project Owners / Editors<br/>Public access: blocked"]
  end

  subgraph DWH["BigQuery · europe-west1 · dbt in image ytno-dbt (L06)"]
    WH[("ytno_warehouse · L04<br/>7 native tables from bronze/postgres<br/>orders_p, order_items_p: month partitions<br/>mv_daily_demand · ext_clickstream<br/>cap 1 GiB per query")]
    SLV[("Silver · ytno_silver · L05<br/>dbt: 8 staging, 3 intermediate<br/>views, 3 most-read as tables (L09)<br/>erasure list (L10)<br/>deduplicated, typed, twins flagged")]
    GLD[("Gold · ytno_gold · L05<br/>dbt tables: fct_order_items, fct_daily_demand<br/>dim_product, dim_date, dim_country<br/>58 tests on every build")]
  end

  subgraph USE["Consumers"]
    ML["ML team<br/>daily demand"]
    ANA["Analysts<br/>revenue, deliveries, funnel"]
  end

  PG -->|"daily, incremental"| EXT --> BRZ
  PG -->|orders| HAND --> BRZ
  KF -->|"continuous, batches ≤ 1,000 / 300 s"| CON --> BRZ
  CON -->|invalid| DLQ
  CSV -->|"L02 · legacy_to_bronze.py<br/>135 objects, 0.1 GiB"| ONE --> BRZ
  BRZ -->|"load (L04)"| WH --> SLV --> GLD
  GLD --> ML
  GLD --> ANA

  AF{{"Airflow 3.3 · L07 · DAG ytno_daily, @daily<br/>[ingest_postgres, ingest_clickstream]<br/>→ load_warehouse (bq load --replace)<br/>→ dbt_silver → dbt_gold (gold only if silver tests pass)<br/>alert to Discord on final failure"}} -.-> ING
  AF -.->|"load_warehouse"| WH
  AF -.->|"dbt_silver, dbt_gold"| DWH
  TF{{"Terraform 1.16 · L08 · infra/terraform/<br/>declares the bronze bucket, its lifecycle and member access,<br/>ytno_warehouse, ytno_silver, ytno_gold<br/>state in gs://data-engineering-i2-ytno-tfstate (versioned)<br/>fmt + validate on every PR<br/>L09: labels team, environment, pipeline, layer on everything<br/>L10: taxonomy ytno-data-classes, dataset access authoritative"}} -.-> LAKE
  TF -.-> DWH
```

Two-tier: a lake for raw data, a warehouse for what people query —
[ADR-0001](adr/0001-target-architecture.md). Technologies after Cloud Storage
and BigQuery are the course's planned stack; each one gets its own ADR in the
lesson that builds it.

**Two rules the diagram encodes:**
- Consumers read **gold only**. Nobody queries bronze or the operational
  database for analytics.
- Passwords and card numbers **never reach bronze**: they are excluded at
  ingestion, not filtered downstream.

## Layers

| Layer | What lands here | What it guarantees | Who reads it |
|---|---|---|---|
| Bronze | Every source exactly as it arrived: tables from PostgreSQL, clickstream events, the legacy CSV extract, as partitioned Parquet in Cloud Storage | Nothing is cleaned, deduplicated or dropped, so any later layer can be rebuilt from it. Append-only. Secret columns (`pwd`, `card_no`, `cvv`) are never present | The loading jobs only. No person, no dashboard |
| Silver | One staging model per source table, in BigQuery, built by dbt | Typed columns, one agreed version of each record: duplicate orders removed, phones as text, NA-like strings turned into nulls. Each known defect fixed in exactly one model | Gold models and engineers |
| Gold | Star schemas: facts at declared grains (e.g. `fct_daily_demand`, `fct_order_items`) and their dimensions (`dim_product`, `dim_date`, …) | Every fact table states its grain and has a uniqueness test on it; relationships across the star are tested; personal data limited to what a consumer needs (country, not address) | ML team, analysts |

## Decisions

| ADR | Decision | Status |
|---|---|---|
| [0001](adr/0001-target-architecture.md) | Two-tier: Cloud Storage lake for bronze, BigQuery warehouse for silver and gold | accepted |
| [0002](adr/0002-bronze-layout.md) | Bronze as Snappy Parquet; month partitions for orders and payments, export-date partitions for the rest | accepted |
| [0003](adr/0003-ingestion-modes.md) | Incremental on identity keys for the database, full refresh for products, at-least-once consumer for the clickstream | accepted |
| [0004](adr/0004-warehouse-pricing.md) | BigQuery on demand, `maximum_bytes_billed` 1 GiB per query | accepted |
| [0005](adr/0005-materialisations.md) | Silver as views, gold as tables | accepted, amended L09: three silver models as tables |
| [0006](adr/0006-image-tags.md) | Images tagged `<date>-<sha>` in the course's Artifact Registry, 3 newest kept | accepted |
| [0007](adr/0007-idempotency.md) | Reruns are safe: positions saved after the write, warehouse replaced from bronze, silver and gold rebuilt by dbt | accepted |
| [0008](adr/0008-remote-state.md) | Terraform state in a versioned Cloud Storage bucket, `gs://data-engineering-i2-ytno-tfstate` | accepted |
| [0009](adr/0009-cost-attribution.md) | Spend attributed by four labels on every resource and on every dbt query job; a project per team and required tags at ten teams | accepted |
| [0010](adr/0010-data-classification.md) | Access decided by the class of a column (policy tags `pii-contact`, `pii-location`), dataset access as the outer wall, gold free of personal classes | accepted |

## Change log

| Lesson | What changed |
|---|---|
| L01 | First version: target architecture, layer guarantees |
| L02 | Bronze bucket built: name, region, layout, lifecycle and who can read it ([iam](../infra/iam.md)). Legacy export landed by hand; ingestion and warehouse still planned |
| L03 | Three paths into bronze instead of a person with a laptop: connector (7 tables), hand-written extractor, Kafka consumer with a DLQ. The connector repeats itself (`--every`) and the consumer runs continuously; a scheduler with retries and alerts is lesson 7 ([failure modes](ingestion-failure-modes.md)) |
| L04 | Bronze working set loaded into BigQuery `ytno_warehouse`; month partitions and clustering where they pay, daily-demand materialised view, 1 GiB cap ([tuning](warehouse-tuning.md), [slow-query runbook](runbooks/slow-query.md)) |
| L05 | Silver and gold built by dbt in `transform/`: twins removed, address and review fan-outs handled, grains declared and tested ([acceptance criteria](acceptance-criteria.md), [lineage](lineage.md)) |
| L06 | Ingestion and dbt packaged as images `ytno-ingestion` and `ytno-dbt` in Artifact Registry (`dataeng`), pinned, non-root, reproduced byte for byte ([reproduce](reproduce.md)) |
| L07 | Airflow runs the whole pipeline daily with no manual step: both ingestions in parallel, bronze reloaded into `ytno_warehouse`, `dbt build` as the quality gate, alert to Discord ([orchestration](orchestration.md), [failed-run runbook](runbooks/failed-run.md)). The scheduler runs on one laptop, the only machine allowed to write bronze from now on |
| L08 | The bucket, its lifecycle rules, soft delete, labels and the 8 member bindings, and the three datasets, declared in `infra/terraform/` and adopted with import blocks: `terraform plan` prints "No changes". State in a versioned bucket made by hand; `fmt` and `validate` run on every pull request. A drift on the soft-delete window was caused, caught and overwritten; the ML team's service account could not be created (`iam.serviceAccounts.create` denied) ([infra](infra.md), [ADR-0008](adr/0008-remote-state.md)) |
| L09 | Label convention (`team`, `environment`, `pipeline`, `layer`) on every Terraform resource through `default_labels`, on dbt's tables and views, and on every dbt query job; the three most-read silver views stored as tables, which cut a build from 827 to 515 MiB processed ([costs](costs.md), [ADR-0009](adr/0009-cost-attribution.md)) |
| L10 | Every column classified with an owner; access matrix; `phone`, `street_address`, `zip`, `city`, `state` tagged, the tags re-applied by `load_warehouse` after each reload; `projectReaders` and `projectWriters` removed from the datasets; erasure through a hashed list read by staging, tested once ([governance](governance.md), [erasure runbook](runbooks/erasure.md), [ADR-0010](adr/0010-data-classification.md)) |
