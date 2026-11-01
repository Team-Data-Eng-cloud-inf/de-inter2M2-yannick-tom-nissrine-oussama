# Runbook: a query that took 2 seconds now takes 2 minutes

For whoever is on call, who did not build this. Work top to bottom: the
checks are ordered cheapest and most likely first. Each says what it rules in
or out. Stop where a check finds the cause.

**You need:** the slow query's text, a job ID of a slow run, and ideally a job
ID of a run when it was fast. Everything below is in the BigQuery console,
project `data-engineering-i2`, dataset `ytno_warehouse`.

## 0. Find the two jobs

*BigQuery → left menu → **Job history** → Personal history* (or *Project
history*). Filter on the query text. Open one fast run and one slow run in two
tabs. Every comparison below is **slow vs fast**, on the job details pane.

## 1. Was the fast run ever real? — 30 seconds

Open the fast job → **Job information**. Look at **Bytes processed** and the
line **"Results cached"** / *Cache hit*.

- **Cache hit, or 0 B processed:** the "2 seconds" was BigQuery returning a
  stored result. The query was never that fast. **Stop:** nothing is wrong;
  the slow time is the real time. If it is unacceptable, go to step 3 as a
  normal tuning job.
- **Not cached:** the comparison is valid. Continue.

## 2. Did the bytes processed jump? — 1 minute

Compare **Bytes processed** of the two jobs.

- **Jumped (e.g. 650 KB → 8.5 MB):** the query lost its pruning. Open the
  query text and check the filter on the partition column (`order_date` on
  `orders_p`, `order_items_p`, `mv_daily_demand`):
  - the filter is **gone** → put it back;
  - the column is **wrapped in something** BigQuery cannot invert, e.g.
    `FORMAT_DATE('%Y-%m', order_date) = '2026-08'` or
    `CAST(order_date AS STRING) LIKE '2026-08%'` → rewrite as a range on the
    bare column: `order_date BETWEEN '2026-08-01' AND '2026-08-31'`;
  - the filter compares to a **subquery or a non-constant** value → partitions
    cannot be chosen before the run; use a constant or a script variable.
  
  Check it worked: *More → Query settings* untick **Use cached results**, run,
  compare bytes. **Rules in:** lost partition filter. **Stop here if fixed.**
- **Same order of magnitude:** pruning still works. Continue.

## 3. Did the table outgrow its partitioning? — 2 minutes

Run (cache off):

```sql
SELECT table_name, COUNT(*) AS partitions,
       CAST(AVG(total_logical_bytes) AS INT64) AS avg_bytes,
       MAX(total_logical_bytes) AS max_bytes, MAX(last_modified_time) AS last_change
FROM ytno_warehouse.INFORMATION_SCHEMA.PARTITIONS
WHERE table_name IN ('orders_p', 'order_items_p', 'mv_daily_demand')
GROUP BY table_name
```

Reference values on 2026-11-01: `orders_p` **37 partitions of 586 KB on
average**; `order_items_p` 37 of 474 KB.

- **Partition count or average size moved a lot** (e.g. thousands of
  partitions of a few KB, or single partitions of several GB): the grain no
  longer suits the table. Too fine: many tiny partitions, high slot-ms for
  little data (we measured day partitions at 633 slot-ms vs 41 for month, for
  the same bytes). Too coarse: one partition read for a one-day question.
  **Rules in:** partitioning. Re-partition is a change, not an incident:
  escalate (step 7) with these numbers.
- **Unchanged:** continue.

## 4. Did the data change shape? — 2 minutes

On each job → **Execution details** tab. Compare **Records read** of the first
stage(s) and **Records written** of the last stage, slow vs fast.

- **Many more rows in for the same question:** the source grew or was
  duplicated (a re-run that landed the same rows twice; see
  [ingestion failure modes](../ingestion-failure-modes.md)). Check with
  `SELECT COUNT(*), COUNT(DISTINCT order_id) FROM ytno_warehouse.orders`.
- **Many more rows out than in for a join stage:** a join now fans out (a key
  that used to be unique no longer is). **Rules in:** data shape. Fix upstream,
  not in the query.
- **Same counts:** continue.

## 5. Does one stage dominate? — 3 minutes

Still in **Execution details**: the stages are listed with a bar for their
time. Find the stage whose bar is **far longer than its neighbours** (several
times the next one). Note its name (`S02: Join+`, `S03: Aggregate`, …) and
read its steps (*READ*, *JOIN*, *AGGREGATE*, *SORT*).

- **A JOIN stage:** a join on a non-key column, or a join done before a filter
  that could have been applied first. Filter before joining.
- **A SORT stage:** an `ORDER BY` without `LIMIT` over many rows. Add `LIMIT`
  or drop the ordering.
- **No stage stands out:** everything got slower evenly: likely contention,
  go to step 6 then 7.

## 6. Is that stage skewed? — 2 minutes

Click the dominant stage. Compare **Wait / Read / Compute / Write** for
**Avg** and **Max** workers.

- **Max far above Avg** (10× or more): skew. A few workers got most of the
  rows, usually because the join or group key has one very frequent value
  (e.g. a `NULL` key, or one huge buyer). Check:
  `SELECT key, COUNT(*) FROM … GROUP BY key ORDER BY 2 DESC LIMIT 10`. Filter
  out or handle that value separately.
- **Max ≈ Avg:** not skew.

## 7. Stop and escalate

Escalate to the warehouse owner (the group, see `README.md`) instead of
continuing when:

- steps 1–6 found nothing, and the slow run's **Slot time consumed** is close
  to the fast run's while **Duration** is much longer: the query waited for
  slots (on-demand pool busy). Not ours to fix tonight; see
  [ADR-0004](../adr/0004-warehouse-pricing.md), "what would change our mind";
- the fix needs a table rebuilt or re-partitioned (step 3) or an upstream fix
  (step 4);
- a query is refused with **`bytesBilledLimitExceeded`**: the 1 GiB cap did its
  job. Do **not** raise the cap to make it pass; find which step above
  explains the extra bytes.

Write in the escalation: the two job IDs, bytes processed of each, and which
step ruled what out.

## What each problem looks like

| What is actually wrong | What gives it away | Step |
|---|---|---|
| The fast run was cached | Fast job: cache hit / 0 B processed | 1 |
| The query lost its partition filter | Bytes processed jumped; filter gone or column wrapped | 2 |
| The table grew past what its grain suits | Partition count or average size moved | 3 |
| The data changed shape | Records read / written moved for the same query | 4 |
| One stage dominates | One stage's bar far longer than its neighbours | 5 |
| Skew | In that stage, Max worker far above Avg | 6 |
| Slot contention | Same slot time, much longer duration | 7 |
