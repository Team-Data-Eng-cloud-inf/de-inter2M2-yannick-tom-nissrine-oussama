"""Lesson 10: before tagging a column, find out what reads it.

The Data Access audit log is the course's tool, but we cannot read it: on
2026-11-08 `gcloud logging read` returned nothing at all for BigQuery, even
with no filter, which is what a missing roles/logging.privateLogViewer looks
like. INFORMATION_SCHEMA.JOBS is the fallback: it keeps every job's text for
180 days, so it shows who read a table and whether the query named a column.

  python governance/who_reads.py > governance/results/who-reads-$(date +%F).txt
"""

from google.cloud import bigquery

PROJECT = "data-engineering-i2"
bq = bigquery.Client(project=PROJECT)
cfg = bigquery.QueryJobConfig(maximum_bytes_billed=1024**3, use_query_cache=False,
                              labels={"team": "ytno", "pipeline": "governance", "environment": "lab"})

SQL = r"""
SELECT
  user_email,
  IFNULL(REGEXP_EXTRACT(query, r'"node_id": "([^"]+)"'), job_type) AS reader,
  -- SQL comments removed first: dbt models document the columns they drop.
  REGEXP_CONTAINS(LOWER(REGEXP_REPLACE(REGEXP_REPLACE(query, r'(?s)/\*.*?\*/', ''), r'--[^\n]*', '')),
                  r'\bselect\s+\*|\.\*|street_address|\bphone\b|\bzip\b|\bcity\b|\bstate\b') AS names_pii_or_star,
  COUNT(*) AS jobs,
  MIN(DATE(creation_time)) AS first_day,
  MAX(DATE(creation_time)) AS last_day,
  ANY_VALUE(SUBSTR(REGEXP_REPLACE(REGEXP_REPLACE(query, r'/\*.*?\*/', ''), r'\s+', ' '), 1, 160)) AS example
FROM `region-europe-west1`.INFORMATION_SCHEMA.JOBS, UNNEST(referenced_tables) AS t
WHERE t.dataset_id = 'ytno_warehouse' AND t.table_id = @table
  AND creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 180 DAY)
GROUP BY 1, 2, 3
ORDER BY first_day, jobs DESC
"""

for table in ("shipping_details", "review", "customer_shipping", "orders"):
    print(f"\n## Jobs that read ytno_warehouse.{table} (last 180 days)\n")
    print("user | reader (dbt node or job type) | names a PII column or * | jobs | first | last | example")
    job = bq.query(SQL, job_config=bigquery.QueryJobConfig(
        **{k: getattr(cfg, k) for k in ("maximum_bytes_billed", "use_query_cache", "labels")},
        query_parameters=[bigquery.ScalarQueryParameter("table", "STRING", table)]))
    for r in job.result():
        print(f"{r.user_email} | {r.reader} | {r.names_pii_or_star} | {r.jobs} | {r.first_day} | {r.last_day} | {r.example}")
