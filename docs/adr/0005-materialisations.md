# ADR-0005: Silver as views, gold as tables

- **Status:** accepted, amended in L09 (below)
- **Date:** 2026-11-02
- **Author:** Yannick Martini
- **Lesson:** L05

## Context

dbt builds 15 models (10 silver, 5 gold) from the bronze working set in
`ytno_warehouse` ([lineage](../lineage.md)). Each model is either a **view**
(a stored query, run again by whoever reads it) or a **table** (a stored
result, rebuilt by `dbt build`). The choice is one line of config and almost
invisible in the code, but it decides who pays for each read and how fresh
each answer is.

Facts from the build of 2026-11-02:

| Fact | Value |
|---|---|
| Whole `dbt build` | 33 s, 15 models and 58 tests |
| Bytes processed to build the 5 gold tables | 126.4 MiB (dim_country 9.6, dim_date 10.7, dim_product 27.1, fct_order_items 69.6, fct_daily_demand 9.4) |
| Largest gold table | `fct_order_items`, 205.8k rows; `fct_daily_demand` 205.0k rows |
| Freshness consumers need | daily ([data flows](../data-flows.md)); bronze is loaded daily (ADR-0003) |
| Who reads gold | the ML team daily; analysts many times a day |

`fct_order_items` alone processes 69.6 MiB to build, because it reads silver
views that re-run their deduplication and twin detection underneath. A view
in front of it would make **every analyst query** pay those 69.6 MiB again.

## Options considered

| Option | Buys you | Costs you |
|---|---|---|
| Everything as views | Always as fresh as bronze; nothing stored | Every consumer query re-runs staging, the twin rule and the joins: ~70 MiB per question instead of a few MiB, and a slow answer |
| Everything as tables | Fast, cheap reads everywhere | Stale between runs; every silver step stored a second time; a rebuild of 10 more tables |
| **Views, then tables (ours)** | Silver always reflects bronze, stores nothing; gold is fast and cheap to read | One rebuild step; gold is only as fresh as the last `dbt build` |
| Incremental marts | Rebuilds only new days: cheap at scale | We must define what "new" means: the twin of an order arrives up to 4 days later and must remove a row already built; late order lines too |

## Decision

- **Silver** (`staging/`, `intermediate/`): **views**, in `ytno_silver`. Only
  dbt and engineers read them, a few times per build.
- **Gold** (`marts/`): **tables**, in `ytno_gold`, partitioned by month of
  `order_date` and clustered (`p_id`, `country_code`) for the two facts, like
  the tuned tables of lesson 4.

Set once in `transform/dbt_project.yml` (`+materialized`), not per model.

## Consequences

- **Gold is as fresh as the last build.** With a daily build, the ML team's
  table is at most a day old, which is what it needs.
- **Building costs ~126 MiB of processing**, every time, whatever changed:
  $0.0009 a build at $7.50 per TiB, and well under the 1 GiB cap.
- **Silver costs nothing to store and is never stale**, but a heavy ad hoc
  query on a silver view re-runs it in full: engineers should query gold.

## What would change our mind

- **The build took an hour**, or its bytes approached the 1 GiB cap (at
  roughly 15× today's volume, `fct_order_items` alone would reach it): make
  `fct_order_items` and `fct_daily_demand` **incremental** on `order_date`,
  rebuilding the last 5 days each run so that a twin arriving 4 days late can
  still remove its order. The price: a `unique_key`, a look-back window to
  maintain, and a full refresh whenever the twin rule changes.
- **A consumer needed minute-fresh data**: a view over gold's logic for that
  one consumer, or a streaming path (ADR-0001), not views everywhere.
- **Silver queried often by people**: materialise the heavy intermediate model
  (`int_orders_deduplicated`) as a table.

## Amendment, lesson 9 (2026-11-08)

The third case above happened, but for tests rather than people: measured per
build, **77 % of a `dbt build`'s bytes were tests**, most of them re-running
silver views (costs.md §4). `stg_product`, `stg_order_items` and
`int_orders_deduplicated` are now **tables**, set with a `config` line in each
model rather than in `dbt_project.yml`: the scheduled pipeline mounts the
models over its image, so the change reaches it without a new image. One build:
827.0 → 515.5 MiB processed, for 36.7 MiB more stored. The other silver models
stay views.
