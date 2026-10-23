# ADR-0001: Land raw data in a Cloud Storage lake, model it in a BigQuery warehouse (two-tier)

- **Status:** accepted
- **Date:** 2026-10-23
- **Author:** Yannick Martini
- **Lesson:** L01

## Context

Albert's Marketplace is a European online marketplace for beauty products. Its
only copy of the business is an operational PostgreSQL database written by the
storefront, plus a Kafka topic of clickstream events that nothing stores today
(see [data flows](../data-flows.md)). We must build the platform that turns
these into data that analysts, finance and the ML team can trust.

The facts that matter, with their source:

| Fact | Figure | Source |
|---|---|---|
| Volume today | 27 tables; 222,644 orders, 408,560 order lines, 130,766 customers, 42,858 products | company dataset card, v1.0.0 |
| Size today | 66 MB database dump, ~75 MB CSV export (orders 13.3 MB, order lines 10.4 MB) | release assets; project brief |
| Growth | ~200 orders per simulated day, clock ×15, so ~3,000 orders per real day | company README (`ORDERS_PER_DAY`, `CLOCK_ACCELERATION`) |
| Data types | Relational tables; JSON events with a `schema_version`; free text (reviews, product descriptions); image URLs, no image files | dataset card; `generators/live/traffic.py` |
| Main request | Units sold per product, per country, per day, for the ML team | project brief, step 1 |
| Freshness needed | Daily for every consumer we know of (flows 5 to 9) | [data flows](../data-flows.md) |
| Data quality | Every order duplicated, phones that lose a leading zero, NA-like strings, prices below half a cent | dataset card, "Deliberate defects" |
| Sensitive data | Plaintext passwords, card numbers with CVV, names, phones, addresses | dataset card |
| Team | Four MSc students, comfortable in SQL and Python, ten weeks, one shared GCP project in `europe-west1` | course setup |
| Price model | BigQuery on demand: $7.50 per TiB scanned in `europe-west1`, first TiB per month free | course, lesson 4 |

Two consequences shape the decision. First, the data is small: the whole
history fits in a few hundred megabytes, far below the scale where a
distributed engine pays for itself. Second, the data is dirty on purpose, so we
need to keep the raw version untouched as evidence while we fix it downstream.

## Options considered

| Option | For | Against |
|---|---|---|
| **Warehouse only** (BigQuery for everything, raw included) | One system, SQL everywhere, column-level security built in, nothing to synchronise | The raw copy lives in the same place we transform, so a bad `CREATE OR REPLACE` can destroy the evidence; ingestion is coupled to the warehouse's load formats; the clickstream must be shaped into tables before we have decided its schema |
| **Lake only** (Parquet in Cloud Storage, queried in place) | Cheapest storage, keeps every format as it arrived, replayable | No tests, no grains, no column-level access control on files; every consumer re-reads and re-cleans the same files; the ML team and finance would compute the same figures in different notebooks (the "computed twice" problem in our data flows) |
| **Two-tier** (lake for bronze, warehouse for silver and gold) | Raw data kept unchanged and replayable in the bucket; consumers only ever read the warehouse; SQL, dbt tests and policy tags where people query; each tier uses the tool it is good at | Two systems, two access models (Cloud Storage IAM and BigQuery IAM), a load step between them, and the same data stored twice |
| **Lakehouse** (open table format such as Iceberg on Cloud Storage, read through BigLake) | One copy of the data, open format readable by several engines, warehouse-like tables on lake storage | More moving parts (table format, catalogue, compaction, snapshots) to learn and operate in ten weeks; its main benefit, several engines on the same tables, is something nobody here asked for; at a few hundred MB, the duplication it saves is worth cents |

## Criteria

Scored from 1 (poor fit) to 3 (good fit) for Albert's Marketplace today.

| Criterion | Warehouse only | Lake only | Two-tier | Lakehouse | Why |
|---|:-:|:-:|:-:|:-:|---|
| **Workload**: daily SQL aggregates and one ML training table | 3 | 1 | 3 | 3 | Every known consumer asks SQL-shaped questions at daily grain |
| **Data types**: tables, JSON events, free text | 2 | 3 | 3 | 3 | The clickstream should land before we commit to its schema; the bucket accepts it as it arrives |
| **Freshness**: daily is enough | 3 | 3 | 3 | 3 | No consumer needs sub-hour data, so no option is excluded by latency |
| **Team and skills**: four students, SQL and Python, ten weeks | 3 | 2 | 3 | 1 | A lakehouse adds a table format and a catalogue to learn on top of everything else |
| **Cost**: hundreds of MB, free tier | 3 | 3 | 3 | 2 | Storing the data twice costs cents at this size; operating a lakehouse costs time |
| **Governance**: passwords, cards, PII | 2 | 1 | 3 | 2 | We need an immutable raw copy *and* column-level control where people query. Only two-tier gives both with managed features (bucket IAM + BigQuery policy tags) |
| **Total** | 16 | 13 | **18** | 14 | |

Freshness does not separate the options; governance and team skills do.

## Decision

We build a **two-tier platform**: raw data lands unchanged as partitioned
Parquet in a Cloud Storage bucket in `europe-west1` (bronze), and is loaded into
BigQuery, where dbt builds the cleaned layer (silver) and the star schemas
(gold). Consumers read gold only; nobody queries bronze or the operational
database for analytics.

## Consequences

**Easier**

- Re-running any transformation from the original data: bronze is never
  modified, so a bug in silver is fixed by rebuilding, not by re-extracting.
- Testing what we publish: grains, uniqueness and relationships are dbt tests in
  the warehouse, where every consumer reads.
- Protecting personal data where it is queried: BigQuery policy tags on columns,
  and a bucket that only the ingestion and loading jobs can read.
- Landing the clickstream before its schema is settled.

**Harder**

- Two places to secure, with two IAM models, and two places to delete from when
  a customer asks to be erased (lesson 10).
- A load step between the bucket and the warehouse, which can fail or run twice
  and must be idempotent (lesson 7).
- Two copies of the same data to pay for and keep consistent.

**What we will watch, and what would change our mind**

- **Bytes scanned per day in BigQuery.** On demand stays cheap while we are far
  under 1 TiB a month. A sustained climb towards several TiB would reopen the
  pricing question, not the architecture.
- **A second engine.** If the ML team needed Spark or Python to read the same
  tables at scale, the duplication would start to cost more than the lakehouse's
  complexity, and we would revisit Iceberg through BigLake.
- **Freshness.** If a consumer needed minute-fresh clickstream data, we would add
  a streaming path into BigQuery alongside the batch one, not replace the
  architecture.
- **Bronze must stay unmodified.** The moment someone "just fixes" a file in the
  bucket, the main reason for this decision is gone.