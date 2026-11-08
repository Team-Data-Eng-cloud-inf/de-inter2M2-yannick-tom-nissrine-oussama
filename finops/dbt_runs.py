"""Lesson 9: what one `dbt build` scans, run by run and node by node.

Read-only (INFORMATION_SCHEMA.JOBS only). dbt writes a comment at the top of
every query with the node it runs; that is how a byte is traced to a model or
a test. Jobs closer than 10 minutes apart are counted as one run.

  python finops/dbt_runs.py > finops/results/dbt-runs-$(date +%F).txt
"""

from google.cloud import bigquery

PROJECT, REGION, DAYS = "data-engineering-i2", "region-europe-west1", 30
bq = bigquery.Client(project=PROJECT)
cfg = bigquery.QueryJobConfig(maximum_bytes_billed=1024**3, use_query_cache=False,
                              labels={"team": "ytno", "pipeline": "finops-measure"})

BASE = f"""
WITH j AS (
  SELECT creation_time, user_email, total_bytes_processed AS b, total_bytes_billed AS bb,
         REGEXP_EXTRACT(query, r'"node_id": "([^"]+)"') AS node,
         (SELECT value FROM UNNEST(labels) WHERE key = 'invocation_id') AS inv,
         (SELECT value FROM UNNEST(labels) WHERE key = 'layer') AS layer
  FROM `{REGION}`.INFORMATION_SCHEMA.JOBS
  WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DAYS} DAY)
    AND job_type = 'QUERY' AND STARTS_WITH(query, '/* {{"app": "dbt"')
    AND REGEXP_CONTAINS(query, r'"profile_name": "ytno"')),
g AS (
  SELECT *, IF(TIMESTAMP_DIFF(creation_time,
      LAG(creation_time) OVER (PARTITION BY user_email ORDER BY creation_time), MINUTE) <= 10, 0, 1) AS new_run
  FROM j),
r AS (SELECT *, SUM(new_run) OVER (PARTITION BY user_email ORDER BY creation_time) AS run_no FROM g)
"""


def show(title, sql):
    print(f"\n## {title}\n")
    rows = list(bq.query(BASE + sql, job_config=cfg).result())
    cols = list(rows[0].keys()) if rows else []
    print(" | ".join(cols))
    for row in rows:
        print(" | ".join(str(row[c]) for c in cols))


show("Runs: one row per dbt invocation (jobs < 10 min apart)", """
SELECT user_email, run_no, MIN(creation_time) AS started, COUNT(*) AS queries,
       COUNTIF(STARTS_WITH(node, 'test.')) AS test_queries,
       ROUND(SUM(b) / POW(2, 20), 1) AS mib_processed,
       ROUND(SUM(IF(STARTS_WITH(node, 'test.'), b, 0)) / POW(2, 20), 1) AS mib_by_tests,
       ROUND(SUM(bb) / POW(2, 20), 1) AS mib_billed
FROM r GROUP BY 1, 2 ORDER BY started""")

show("Nodes: average MiB per execution, across all runs, top 25", """
SELECT node, COUNT(*) AS executions, ROUND(AVG(b) / POW(2, 20), 2) AS avg_mib,
       ROUND(SUM(b) / POW(2, 20), 1) AS total_mib
FROM r GROUP BY 1 ORDER BY total_mib DESC LIMIT 25""")

# From lesson 9 every dbt job carries labels: one invocation_id is one run,
# exactly, with no 10-minute guess. Shown per layer and per node kind.
show("Labelled runs (lesson 9 onwards): one row per invocation_id", """
SELECT inv AS invocation_id, user_email, MIN(creation_time) AS started, COUNT(*) AS queries,
       COUNTIF(STARTS_WITH(node, 'test.')) AS test_queries,
       ROUND(SUM(b) / POW(2, 20), 1) AS mib_processed,
       ROUND(SUM(IF(STARTS_WITH(node, 'test.'), b, 0)) / POW(2, 20), 1) AS mib_by_tests,
       ROUND(SUM(IF(layer = 'silver', b, 0)) / POW(2, 20), 1) AS mib_silver,
       ROUND(SUM(IF(layer = 'gold', b, 0)) / POW(2, 20), 1) AS mib_gold,
       ROUND(SUM(bb) / POW(2, 20), 1) AS mib_billed
FROM r WHERE inv IS NOT NULL GROUP BY 1, 2 ORDER BY started""")

print("\n## Storage of our tables (__TABLES__, logical bytes)\n")
print("dataset | table | type | rows | mib | last_modified")
for ds in ("ytno_warehouse", "ytno_silver", "ytno_gold"):
    q = f"""SELECT dataset_id, table_id, type, row_count, ROUND(size_bytes/POW(2,20),2) AS mib,
                   DATE(TIMESTAMP_MILLIS(last_modified_time)) AS last_modified
            FROM `{PROJECT}.{ds}.__TABLES__` ORDER BY size_bytes DESC"""
    try:
        for row in bq.query(q, job_config=cfg).result():
            kind = {1: "table", 2: "view", 3: "external"}.get(row.type, row.type)
            print(f"{row.dataset_id} | {row.table_id} | {kind} | {row.row_count} | {row.mib} | {row.last_modified}")
    except Exception as e:
        print(f"{ds}: FAILED {str(e).splitlines()[0][:200]}")
