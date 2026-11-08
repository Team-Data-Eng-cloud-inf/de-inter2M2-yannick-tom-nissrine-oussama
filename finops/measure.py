"""Lesson 9: measure what the platform consumes, in units (bytes), not money.

Read-only. Every query is a SELECT on INFORMATION_SCHEMA or a listing of the
bucket; nothing is created, changed or deleted. Each query is capped by
maximum_bytes_billed (ADR-0004), and INFORMATION_SCHEMA reads are tiny.

Run from the repository root, signed in with `gcloud auth application-default login`:
  python finops/measure.py > finops/results/measure-$(date +%F).txt

Why units: the course runs inside the free tier, so every cost reads 0.00.
Bytes scanned and bytes stored are never zero (lesson 9, section 7).
"""

import sys
from collections import defaultdict

from google.cloud import bigquery, storage

PROJECT = "data-engineering-i2"
REGION = "region-europe-west1"
PREFIX = "ytno"
BUCKETS = [f"{PROJECT}-{PREFIX}-bronze", f"{PROJECT}-{PREFIX}-tfstate"]
DAYS = 30
CAP = 1 * 1024**3  # 1 GiB per query, ADR-0004

bq = bigquery.Client(project=PROJECT)


def run(title, sql, params=()):
    print(f"\n## {title}\n")
    cfg = bigquery.QueryJobConfig(
        maximum_bytes_billed=CAP,
        use_query_cache=False,
        labels={"team": PREFIX, "pipeline": "finops-measure", "environment": "lab", "layer": "ops"},
        query_parameters=list(params),
    )
    try:
        rows = list(bq.query(sql, job_config=cfg).result())
    except Exception as e:  # keep going: one refused view must not hide the rest
        print(f"FAILED: {type(e).__name__}: {str(e).splitlines()[0][:300]}")
        return []
    if not rows:
        print("(no rows)")
        return []
    cols = list(rows[0].keys())
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join("" if r[c] is None else str(r[c]) for c in cols))
    return rows


# Our work = jobs that touched a ytno_ dataset, whoever ran them. The project is
# shared by the whole cohort, so the project total is not ours.
OURS = f"""
  EXISTS (SELECT 1 FROM UNNEST(referenced_tables) t WHERE STARTS_WITH(t.dataset_id, '{PREFIX}_'))
  OR STARTS_WITH(destination_table.dataset_id, '{PREFIX}_')
"""
JOBS = f"`{REGION}`.INFORMATION_SCHEMA.JOBS"

# 1. The shape: per day, zero-filled, so a day with nothing is a 0 and not a gap.
run(
    f"1. Our BigQuery work per day, last {DAYS} days (zero-filled)",
    f"""
    WITH days AS (
      SELECT d AS day FROM UNNEST(GENERATE_DATE_ARRAY(
        DATE_SUB(CURRENT_DATE(), INTERVAL {DAYS - 1} DAY), CURRENT_DATE())) AS d),
    jobs AS (
      SELECT DATE(creation_time) AS day, job_type, total_bytes_processed, total_bytes_billed
      FROM {JOBS}
      WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
        AND ({OURS}))
    SELECT day,
           COUNTIF(job_type = 'QUERY') AS queries,
           COUNTIF(job_type = 'LOAD') AS loads,
           ROUND(IFNULL(SUM(total_bytes_processed), 0) / POW(2, 30), 3) AS gib_processed,
           ROUND(IFNULL(SUM(total_bytes_billed), 0) / POW(2, 30), 3) AS gib_billed
    FROM days LEFT JOIN jobs USING (day)
    GROUP BY day ORDER BY day
    """,
)

# 2. Who and what: the statements that scanned the most.
run(
    f"2. Top 15 statements by bytes processed, last {DAYS} days",
    f"""
    SELECT user_email,
           REGEXP_EXTRACT(job_id, r'^[a-z_]+') AS job_kind,
           SUBSTR(REGEXP_REPLACE(query, r'\\s+', ' '), 1, 110) AS statement,
           COUNT(*) AS runs,
           ROUND(SUM(total_bytes_processed) / POW(2, 30), 3) AS gib_processed,
           MIN(DATE(creation_time)) AS first_day,
           MAX(DATE(creation_time)) AS last_day
    FROM {JOBS}
    WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
      AND job_type = 'QUERY' AND ({OURS})
    GROUP BY 1, 2, 3
    ORDER BY gib_processed DESC
    LIMIT 15
    """,
)

# 3. Per person and per job label: how much is attributable today.
run(
    f"3. Our work by person, and whether the job carried a team label, last {DAYS} days",
    f"""
    SELECT user_email,
           IFNULL((SELECT value FROM UNNEST(labels) WHERE key = 'team'), '(no team label)') AS team_label,
           COUNT(*) AS jobs,
           ROUND(SUM(total_bytes_processed) / POW(2, 30), 3) AS gib_processed
    FROM {JOBS}
    WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
      AND ({OURS})
    GROUP BY 1, 2 ORDER BY gib_processed DESC
    """,
)

# 4. Storage: every table we keep, and whether anything read it in 30 days.
run(
    "4. Storage per table in our datasets, and the last time a job read it",
    f"""
    WITH reads AS (
      SELECT t.dataset_id, t.table_id, MAX(DATE(creation_time)) AS last_read, COUNT(*) AS reads_30d
      FROM {JOBS}, UNNEST(referenced_tables) t
      WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
      GROUP BY 1, 2)
    SELECT s.table_schema AS dataset, s.table_name, tb.table_type,
           s.total_rows,
           ROUND(s.total_logical_bytes / POW(2, 20), 2) AS logical_mib,
           ROUND(s.active_logical_bytes / POW(2, 20), 2) AS active_mib,
           ROUND(s.long_term_logical_bytes / POW(2, 20), 2) AS long_term_mib,
           ROUND(s.time_travel_physical_bytes / POW(2, 20), 2) AS time_travel_mib,
           DATE(tb.creation_time) AS created,
           r.last_read, IFNULL(r.reads_30d, 0) AS reads_30d
    FROM `{REGION}`.INFORMATION_SCHEMA.TABLE_STORAGE s
    LEFT JOIN `{REGION}`.INFORMATION_SCHEMA.TABLES tb
      ON tb.table_schema = s.table_schema AND tb.table_name = s.table_name
    LEFT JOIN reads r ON r.dataset_id = s.table_schema AND r.table_id = s.table_name
    WHERE STARTS_WITH(s.table_schema, '{PREFIX}')
    ORDER BY s.total_logical_bytes DESC
    """,
)

# 5. Materialized views refresh by themselves: work nobody asked for today.
run(
    f"5. Automatic materialized-view refreshes on our datasets, last {DAYS} days",
    f"""
    SELECT DATE(creation_time) AS day, destination_table.dataset_id AS dataset,
           destination_table.table_id AS mv, COUNT(*) AS refreshes,
           ROUND(SUM(total_bytes_processed) / POW(2, 20), 2) AS mib_processed
    FROM {JOBS}
    WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
      AND STARTS_WITH(job_id, 'materialized_view_refresh')
      AND STARTS_WITH(destination_table.dataset_id, '{PREFIX}')
    GROUP BY 1, 2, 3 ORDER BY day
    """,
)

# 6. Our datasets and their labels, as BigQuery sees them now.
run(
    "6. Our datasets and their labels",
    f"""
    SELECT schema_name AS dataset, DATE(creation_time) AS created, option_value AS labels
    FROM `{REGION}`.INFORMATION_SCHEMA.SCHEMATA_OPTIONS
    RIGHT JOIN `{REGION}`.INFORMATION_SCHEMA.SCHEMATA USING (schema_name)
    WHERE STARTS_WITH(schema_name, '{PREFIX}') AND (option_name = 'labels' OR option_name IS NULL)
    ORDER BY dataset
    """,
)

# 7. Where is the billing export? We are given a view (demo guide, section 6).
run(
    "7. Billing export or billing view visible in the project",
    f"""
    SELECT table_schema, table_name, table_type
    FROM `{REGION}`.INFORMATION_SCHEMA.TABLES
    WHERE REGEXP_CONTAINS(LOWER(table_name), r'billing|cost')
       OR REGEXP_CONTAINS(LOWER(table_schema), r'billing|cost|finops')
    ORDER BY 1, 2
    """,
)

# 8. The buckets: bytes and object count, by top-level folder.
print("\n## 8. Cloud Storage: bytes and objects per bucket and folder\n")
gcs = storage.Client(project=PROJECT)
for name in BUCKETS:
    try:
        b = gcs.get_bucket(name)
        sizes, counts = defaultdict(int), defaultdict(int)
        for blob in gcs.list_blobs(name):
            key = "/".join(blob.name.split("/")[:3])
            sizes[key] += blob.size or 0
            counts[key] += 1
        print(f"{name} | labels={b.labels} | {sum(counts.values())} objects | "
              f"{sum(sizes.values()) / 2**30:.4f} GiB")
        for k in sorted(sizes):
            print(f"  {k} | {counts[k]} objects | {sizes[k] / 2**20:.2f} MiB")
    except Exception as e:
        print(f"{name}: FAILED {type(e).__name__}: {str(e)[:200]}")

print("\nDone. Nothing was changed.", file=sys.stderr)
