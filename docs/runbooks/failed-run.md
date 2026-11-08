# Runbook: the daily pipeline failed

For whoever is on call, who did not build this. Work top to bottom and stop
where a step finds the cause. Everything here was seen for real during the
lesson 7 runs of 2026-11-03 to 2026-11-06 ([orchestration](../orchestration.md)).

**The pipeline:** DAG `ytno_daily` in Airflow, once a day:
`[ingest_postgres, ingest_clickstream] >> load_warehouse >> dbt_silver >> dbt_gold`.
It runs on the scheduler machine (today Oussama's laptop): Airflow in
`C:\de\l07`, the company stack in `C:\de\albert-marketplace`.

## 1. How do I know something is wrong?

A task that has failed for the last time (after its retries) sends:

- a message in the Discord server **ytno-pipeline**, channel `#général`:
  `🔴 ytno_daily / <task> failed after <n> tries`, with the run id and the error;
- the same line in `C:\de\l07\logs\alerts\failures.log`, written even when
  Discord is down.

Retries do not alert: one message means one task that gave up. The DAG run
shows red in the UI at http://localhost:8080 (sign in `airflow` / `airflow`).

**No message does not prove the run worked.** If the UI itself does not open,
nothing is running at all: go to 3c.

## 2. What do I look at first?

The error in the alert is generic (`Docker container failed: {'StatusCode': 1}`):
it says *that* the container failed, never *why*. The why is in the task log.

1. http://localhost:8080 → **Dags** → `ytno_daily`.
2. In the grid, click the **red square** of the failed task in the latest run.
3. Tab **Logs**, scroll to the bottom, read the last lines before
   `Task failed with exception`.

For `dbt_silver` and `dbt_gold`, look for `FAIL` and the line
`Done. PASS=… ERROR=… SKIP=…`: the `FAIL` lines name the test that stopped
the build.

## 3. The things that usually broke

### 3a. `Access Denied: Table data-engineering-i2:ytno_warehouse...`

The jobs run as whoever ran `gcloud auth application-default login` on the
scheduler machine. That person needs **WRITER** on the datasets
`ytno_warehouse`, `ytno_silver` and `ytno_gold` (granted 2026-11-06; before
that only their creator had it, and the dbt task failed with 7 errors and 66
skips). Fix: the dataset owner adds the person in BigQuery → dataset →
Sharing → Permissions. Then clear the task (section 4).

### 3b. Expired Google sign-in

Messages: `Reauthentication failed`, `could not find default credentials`, or
`(bq) You do not currently have an active account selected`. On the
scheduler machine, run both, each opens a browser:

```bash
gcloud auth login
gcloud auth application-default login
```

Then clear the task.

### 3c. Docker, Airflow or the company stack is down

After a restart of the laptop nothing comes back by itself: the UI does not
open, or `ingest_postgres` ends with `connect to PostgreSQL: giving up after
6 attempts`. Start **Docker Desktop**, wait for the whale to stop moving, then:

```bash
cd C:\de\albert-marketplace
docker compose up -d
cd C:\de\l07
docker compose up -d
docker compose ps        # 7 services, all (healthy); give it 3 minutes
```

### 3d. A dbt test failed (the quality gate)

`dbt_silver` or `dbt_gold` red, with `FAIL` lines. This is not an outage: the
data is wrong, and re-running changes nothing (both have `retries=0` for that
reason).

- **`dbt_silver` failed, `dbt_gold` upstream_failed:** gold was **not**
  rebuilt and still holds the last good version. Consumers are safe, but one
  day stale.
- **`dbt_gold` failed:** the marts were already replaced when their tests ran.
  The bad rows **are in gold**: tell the group at once (section 5).

Find the bad rows with the test's compiled SQL (path printed under the `FAIL`
line), then see section 5.

## 4. Is it safe to just re-run it?

**Yes for every task**, with the one exception below. Re-run with: red square
→ **Clear** → tick **Downstream** → Confirm. Why each one is safe is in
[orchestration](../orchestration.md#2-why-running-a-task-twice-is-safe):

| Task | Re-running it | Because |
|---|---|---|
| `ingest_postgres` | Safe; may land a few rows twice | Cursor saved only after the upload; silver deduplicates |
| `ingest_clickstream` | Safe; may land a batch twice | Kafka offset committed only after the write; silver deduplicates |
| `load_warehouse` | Always safe, same result | `bq load --replace`: each table becomes exactly what bronze holds |
| `dbt_silver`, `dbt_gold` | Safe, but a failed **test** fails again | Views and tables are replaced; fix the data first (3d) |

**Do not:**

- start a second run while one is running: both ingestions read the same
  cursor and land the same rows twice;
- delete or edit anything in `C:\de\l07\state\ingestion\`: without its cursor
  `ingest_postgres` re-reads the whole history (about 1.1 M duplicate rows);
- run the ingestion from another laptop: each laptop has its own copy of the
  shop, with different orders under the same `order_id`.

## 5. Who do I tell, and when do I stop?

- **Always:** a line in the group chat with the task, the cause and what you
  did. Owner of the pipeline: Oussama Oubenal.
- **Stop and tell the group** when the same task fails twice after a fix, or
  when a dbt test fails on real data (not a drill): bronze cannot be edited by
  group members (create-only bucket), and gold must never be fixed by hand.
  The fix goes in silver, through a pull request.
