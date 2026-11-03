# ADR-0004: Pay BigQuery on demand, capped at 1 GiB per query

- **Status:** accepted
- **Date:** 2026-11-02
- **Author:** Yannick Martini
- **Lesson:** L04

## Context

BigQuery charges compute in one of two ways: **on demand**, per byte a query
processes, or **capacity**, per slot-hour reserved (Editions). The choice is
made once per project and is easy to get wrong in both directions: capacity
bought for a small workload is money spent on idle slots; on demand with no
ceiling is an open cheque one careless query can cash.

## The workload, in numbers

Measured on 2026-11-01 ([warehouse tuning](../warehouse-tuning.md)), estimated
where marked.

| Part of the workload | Queries per day | Bytes processed each | Per day |
|---|---:|---:|---:|
| dbt build of silver and gold (lesson 5) — *estimated*: ~15 models, each reading at most the working set | 1 | ~170 MB (working set: 169.7 MB) | ~0.17 GB |
| Analysts' questions like Q1–Q3 — *estimated*: 50 a day | 50 | 0.9–19 MB measured (tuned 0.9–4.2 MB) | ≤ 1 GB |
| ML team reading the daily demand — *estimated* | 1 | ~2.4 MB (Q1 tuned reads the whole of 2026) | ~0 |
| **Total** | | | **≤ ~1.2 GB / day ≈ 36 GB / month ≈ 0.035 TiB** |

Concentration in time: one build at night, analysts during office hours. No
query runs long enough for slot contention to matter: the heaviest of the
18 measured used 868 slot-ms, under one slot-second.

## The crossover arithmetic

**On demand:** $7.50 per TiB in `europe-west1` (course figure; the pricing
page's default region shows $6.25), **first TiB each month free**.

**Capacity:** the Standard edition, pay as you go, $0.04 per slot-hour (list
price read 2026-11-02 on the BigQuery pricing page for its default region;
`europe-west1` is at least that), billed per second with a one-minute minimum.

| Capacity scenario | Slot-hours / month | Cost / month | On demand buys the same money's worth at… |
|---|---:|---:|---:|
| 50 slots, office hours (8 h × 22 days) | 8,800 | $352 | (352 / 7.50) + 1 free = **~48 TiB / month** |
| 50 slots, always on (730 h) | 36,500 | $1,460 | **~196 TiB / month** |
| 100 slots, always on | 73,000 | $2,920 | **~390 TiB / month** |

**Our workload is ~0.035 TiB a month: about 1,400 times below the cheapest
crossover, and inside the free TiB.** On demand costs us $0 today; the
smallest sensible reservation would cost about $350 a month to do the same
work.

## Options considered

| Option | For | Against |
|---|---|---|
| **On demand, capped** | $0 at our volume; nothing to size or manage; pay only for what runs | The bill has no upper bound per month, only per query; a loop of cheap queries still adds up |
| On demand, uncapped | Same, and no query is ever refused | One `SELECT *` on a large table, or a missing partition filter, is billed in full |
| Capacity, Standard edition | A predictable bill; heavy queries cost nothing extra | ~$350+ a month for slots we would use a few seconds a day; sizing and autoscaling to manage |
| Capacity, Enterprise with commitment | Lower slot price, more features | A one-year commitment for a workload that does not need one |

## Decision

**On demand**, with `maximum_bytes_billed = 1 GiB` on every job our scripts
and dbt run, and set by hand in the console for ad hoc queries.

What it costs us: no per-month ceiling. A runaway query is stopped at 1 GiB
($0.0073), but a thousand small queries are not stopped by anything. That
gap is closed by a budget alert in lesson 9, which warns but does not stop.

## Consequences

- **Easier:** no capacity to size, monitor or pay for while idle; the cost of
  a query is visible before it runs (dry run) and after (bytes processed).
- **Harder:** every query has to be written to prune (partition filter, no
  `SELECT *`), because on demand bills the scan; the runbook
  ([slow query](../runbooks/slow-query.md)) starts from bytes processed for
  that reason.
- **The cap refuses legitimate queries above 1 GiB.** A full rebuild at 100×
  our volume (17 GB) would trip it; the cap must be raised deliberately, with
  this ADR updated, not worked around.

## What would change our mind

Watch **bytes processed per month**, from the jobs history:

```sql
SELECT DATE_TRUNC(DATE(creation_time), MONTH) AS month,
       SUM(total_bytes_processed) / POW(1024, 4) AS tib
FROM `region-europe-west1`.INFORMATION_SCHEMA.JOBS_BY_USER
WHERE job_type = 'QUERY' GROUP BY month ORDER BY month
```

- **Above ~10 TiB a month** for two months running: re-run the arithmetic
  with the region's real slot price; at ~48 TiB a month, office-hours capacity
  becomes cheaper.
- **Queries queueing** because the on-demand slot pool is busy: a reservation
  buys predictability even before it buys savings.
- **A single legitimate query above 1 GiB:** raise the cap, and record why.
