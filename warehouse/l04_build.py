"""Lesson 4: load bronze into BigQuery, tune it, measure everything.

Creates dataset `ytno_warehouse` (europe-west1) and, from the bronze bucket:
- native tables for the working set (the 7 tables of the PostgreSQL path);
- an external table over the clickstream, left in the bucket;
- tuned copies (partitioned / clustered) and the daily-demand materialised view;
then runs every measurement with the query cache OFF and writes the numbers to
`warehouse/results/l04_results.json` and `.md`. docs/warehouse-tuning.md is
written from those files.

Every query runs with maximum_bytes_billed = MAX_BYTES_BILLED (1 GiB), set
once on the client's default job configuration.

Usage:  python warehouse/l04_build.py
"""

import datetime as dt
import json
import os
import sys
from pathlib import Path

from google.cloud import bigquery

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from _bronze import load_env  # noqa: E402

load_env()
PROJECT = os.environ.get("GCP_PROJECT_ID", "data-engineering-i2")
BUCKET = os.environ.get("BRONZE_BUCKET", "data-engineering-i2-ytno-bronze")
DATASET = os.environ.get("WAREHOUSE_DATASET", "ytno_warehouse")
LOCATION = "europe-west1"
MAX_BYTES_BILLED = 1024 ** 3          # 1 GiB: ~100x our largest scan
PRICE_PER_TIB = 7.50                  # on demand, europe-west1, as used in the course
RESULTS = Path(__file__).resolve().parent / "results"
D = f"`{PROJECT}.{DATASET}`"

client = bigquery.Client(
    project=PROJECT, location=LOCATION,
    default_query_job_config=bigquery.QueryJobConfig(
        use_query_cache=False, maximum_bytes_billed=MAX_BYTES_BILLED),
)
log: dict = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(), "dataset": f"{PROJECT}.{DATASET}",
             "max_bytes_billed": MAX_BYTES_BILLED, "loads": [], "tables": {}, "measures": [],
             "partitions": {}, "ratios": {}, "mv": {}, "queries": [], "cap": {}}


def ddl(sql: str) -> None:
    client.query(sql).result()


def measure(label: str, sql: str, group: str) -> dict:
    job = client.query(sql)
    rows = [dict(r) for r in job.result()]
    out = {"group": group, "label": label, "sql": " ".join(sql.split()),
           "bytes_processed": job.total_bytes_processed, "bytes_billed": job.total_bytes_billed,
           "cache_hit": job.cache_hit, "slot_ms": job.slot_millis,
           "elapsed_ms": int((job.ended - job.started).total_seconds() * 1000),
           "cost_usd": job.total_bytes_processed / 1024 ** 4 * PRICE_PER_TIB,
           "result_preview": [{k: str(v) for k, v in r.items()} for r in rows[:3]]}
    log["measures"].append(out)
    print(f"{group:14} {label:42} {job.total_bytes_processed:>12,} B  "
          f"{out['elapsed_ms']:>6} ms  cache={job.cache_hit}", flush=True)
    return out


def scalar(sql: str):
    return list(client.query(sql).result())[0][0]


# 1. Dataset ---------------------------------------------------------------
ds = bigquery.Dataset(f"{PROJECT}.{DATASET}")
ds.location = LOCATION
ds.labels = {"team": "ytno", "layer": "warehouse", "environment": "lab", "lesson": "l04"}
ds.description = "Bronze working set, tuned tables and the daily-demand view (lesson 4)"
client.create_dataset(ds, exists_ok=True)

# 2. Native tables: the working set, from bronze/postgres --------------------
WORKING_SET = ["orders", "order_items", "review", "product_reviews", "product",
               "customer_shipping", "shipping_details"]
for table in WORKING_SET:
    prefix = f"gs://{BUCKET}/bronze/postgres/{table}"
    hive = bigquery.HivePartitioningOptions()
    hive.mode = "AUTO"
    hive.source_uri_prefix = prefix + "/"
    cfg = bigquery.LoadJobConfig(source_format=bigquery.SourceFormat.PARQUET,
                                 write_disposition="WRITE_TRUNCATE",
                                 hive_partitioning=hive)
    job = client.load_table_from_uri(f"{prefix}/*", f"{PROJECT}.{DATASET}.{table}", job_config=cfg)
    job.result()
    t = client.get_table(f"{PROJECT}.{DATASET}.{table}")
    log["loads"].append({"table": table, "rows": t.num_rows, "bytes": t.num_bytes,
                         "columns": [f.name + ":" + f.field_type for f in t.schema]})
    print(f"loaded {table:18} {t.num_rows:>8} rows {t.num_bytes:>12,} B", flush=True)

# 3. Left external: the clickstream ------------------------------------------
ddl(f"""CREATE OR REPLACE EXTERNAL TABLE {D}.ext_clickstream
WITH PARTITION COLUMNS
OPTIONS (format = 'PARQUET',
         uris = ['gs://{BUCKET}/bronze/clickstream/*'],
         hive_partition_uri_prefix = 'gs://{BUCKET}/bronze/clickstream')""")
measure("clickstream rows (external)", f"SELECT COUNT(*) AS n FROM {D}.ext_clickstream", "external")

# 4. Tuned copies -------------------------------------------------------------
ddl(f"""CREATE OR REPLACE TABLE {D}.orders_p
PARTITION BY DATE_TRUNC(order_date, MONTH) CLUSTER BY buyer_id
OPTIONS (labels = [('team','ytno'),('layer','warehouse')])
AS SELECT * FROM {D}.orders""")
ddl(f"""CREATE OR REPLACE TABLE {D}.orders_pd
PARTITION BY order_date
OPTIONS (labels = [('team','ytno'),('layer','warehouse')])
AS SELECT * FROM {D}.orders""")
ddl(f"""CREATE OR REPLACE TABLE {D}.order_items_p
PARTITION BY DATE_TRUNC(order_date, MONTH) CLUSTER BY p_id
OPTIONS (labels = [('team','ytno'),('layer','warehouse')])
AS SELECT oi.order_id, oi.p_id, oi.qty, oi.price_at_purchase, o.order_date
FROM {D}.order_items oi JOIN {D}.orders o USING (order_id)""")
ddl(f"""CREATE OR REPLACE TABLE {D}.review_c CLUSTER BY buyer_id
OPTIONS (labels = [('team','ytno'),('layer','warehouse')])
AS SELECT * FROM {D}.review""")

for name in ["orders", "orders_p", "orders_pd", "order_items", "order_items_p", "review", "review_c"]:
    t = client.get_table(f"{PROJECT}.{DATASET}.{name}")
    log["tables"][name] = {"rows": t.num_rows, "bytes": t.num_bytes,
                           "partitioning": str(t.time_partitioning.type_) if t.time_partitioning else None,
                           "clustering": t.clustering_fields}
for name in ["orders_p", "orders_pd", "order_items_p"]:
    log["partitions"][name] = dict(list(client.query(f"""
        SELECT COUNT(*) AS partitions, CAST(AVG(total_logical_bytes) AS INT64) AS avg_bytes,
               MIN(total_logical_bytes) AS min_bytes, MAX(total_logical_bytes) AS max_bytes
        FROM {D}.INFORMATION_SCHEMA.PARTITIONS
        WHERE table_name = '{name}' AND partition_id != '__NULL__'""").result())[0])

# 5. Before / after ----------------------------------------------------------
Q2_2026 = "order_date BETWEEN '2026-04-01' AND '2026-06-30'"
for t in ["orders", "orders_p", "orders_pd"]:
    measure(t, f"SELECT COUNT(*) AS orders, COUNT(DISTINCT buyer_id) AS buyers FROM {D}.{t} WHERE {Q2_2026}",
            "T1 orders Q2")
buyer = scalar(f"SELECT buyer_id FROM {D}.orders GROUP BY buyer_id ORDER BY COUNT(*) DESC, buyer_id LIMIT 1")
for t in ["orders", "orders_p"]:
    measure(t, f"SELECT COUNT(*) AS n FROM {D}.{t} WHERE buyer_id = '{buyer}'", "T2 one buyer")
product = scalar(f"""SELECT p_id FROM {D}.order_items_p
                    WHERE order_date BETWEEN '2026-08-01' AND '2026-08-31'
                    GROUP BY p_id ORDER BY SUM(qty) DESC, p_id LIMIT 1""")
measure("order_items JOIN orders", f"""SELECT SUM(oi.qty) AS units FROM {D}.order_items oi
    JOIN {D}.orders o USING (order_id)
    WHERE oi.p_id = '{product}' AND o.order_date BETWEEN '2026-08-01' AND '2026-08-31'""", "T3 one product")
measure("order_items_p", f"""SELECT SUM(qty) AS units FROM {D}.order_items_p
    WHERE p_id = '{product}' AND order_date BETWEEN '2026-08-01' AND '2026-08-31'""", "T3 one product")
for t in ["review", "review_c"]:
    measure(t, f"SELECT rating, COUNT(*) AS n FROM {D}.{t} GROUP BY rating", "T4 ratings")
log["params"] = {"buyer": buyer, "product": product}

# 6. Materialised view and collapse ratios -------------------------------------
log["ratios"] = dict(list(client.query(f"""
SELECT COUNT(*) AS order_lines,
       COUNT(DISTINCT CONCAT(p_id, '|', CAST(order_date AS STRING))) AS product_days,
       COUNT(DISTINCT CONCAT(p_id, '|', CAST(DATE_TRUNC(order_date, ISOWEEK) AS STRING))) AS product_weeks,
       COUNT(DISTINCT CONCAT(p_id, '|', CAST(DATE_TRUNC(order_date, MONTH) AS STRING))) AS product_months,
       COUNT(DISTINCT p_id) AS products, COUNT(DISTINCT order_date) AS days
FROM {D}.order_items_p""").result())[0])
r = log["ratios"]
for grain in ["product_days", "product_weeks", "product_months"]:
    r[f"lines_per_row_{grain}"] = round(r["order_lines"] / r[grain], 3)

mv_sql = f"""CREATE MATERIALIZED VIEW {D}.mv_daily_demand
PARTITION BY DATE_TRUNC(order_date, MONTH) CLUSTER BY p_id
OPTIONS (enable_refresh = true, refresh_interval_minutes = 60,
         labels = [('team','ytno'),('layer','warehouse')])
AS SELECT order_date, p_id, SUM(qty) AS units, COUNT(*) AS order_lines,
          SUM(qty * CAST(price_at_purchase AS NUMERIC)) AS revenue
FROM {D}.order_items_p GROUP BY order_date, p_id"""
ddl(f"DROP MATERIALIZED VIEW IF EXISTS {D}.mv_daily_demand")
try:
    ddl(mv_sql)
    log["mv"]["definition"] = " ".join(mv_sql.split())
except Exception as error:  # noqa: BLE001 - record and fall back without revenue
    log["mv"]["first_attempt_error"] = str(error)[:500]
    mv_sql = mv_sql.replace(",\n          SUM(qty * CAST(price_at_purchase AS NUMERIC)) AS revenue", "")
    ddl(mv_sql)
    log["mv"]["definition"] = " ".join(mv_sql.split())
mv = client.get_table(f"{PROJECT}.{DATASET}.mv_daily_demand")
log["mv"].update({"rows": scalar(f"SELECT COUNT(*) FROM {D}.mv_daily_demand"), "bytes": mv.num_bytes})
AUG = "order_date BETWEEN '2026-08-01' AND '2026-08-31'"
measure("order_items_p", f"SELECT p_id, SUM(qty) AS units FROM {D}.order_items_p WHERE {AUG} GROUP BY p_id",
        "T5 MV")
measure("mv_daily_demand", f"SELECT p_id, SUM(units) AS units FROM {D}.mv_daily_demand WHERE {AUG} GROUP BY p_id",
        "T5 MV")

# 7. Three analytical questions, untuned vs tuned ------------------------------
QUESTIONS = {
    "Q1 monthly revenue 2026": (
        f"""SELECT DATE_TRUNC(o.order_date, MONTH) AS month, SUM(oi.qty) AS units,
               SUM(oi.qty * CAST(oi.price_at_purchase AS NUMERIC)) AS revenue
            FROM {D}.order_items oi JOIN {D}.orders o USING (order_id)
            WHERE o.order_date BETWEEN '2026-01-01' AND '2026-09-14' GROUP BY month ORDER BY month""",
        f"""SELECT DATE_TRUNC(order_date, MONTH) AS month, SUM(units) AS units, SUM(revenue) AS revenue
            FROM {D}.mv_daily_demand
            WHERE order_date BETWEEN '2026-01-01' AND '2026-09-14' GROUP BY month ORDER BY month"""),
    "Q2 top 20 products, last 90 days": (
        f"""SELECT oi.p_id, SUM(oi.qty) AS units FROM {D}.order_items oi JOIN {D}.orders o USING (order_id)
            WHERE o.order_date BETWEEN '2026-06-17' AND '2026-09-14'
            GROUP BY oi.p_id ORDER BY units DESC, oi.p_id LIMIT 20""",
        f"""SELECT p_id, SUM(units) AS units FROM {D}.mv_daily_demand
            WHERE order_date BETWEEN '2026-06-17' AND '2026-09-14'
            GROUP BY p_id ORDER BY units DESC, p_id LIMIT 20"""),
    "Q3 rating of August's top sellers": (
        f"""WITH top AS (SELECT oi.p_id, SUM(oi.qty) AS units FROM {D}.order_items oi
                         JOIN {D}.orders o USING (order_id)
                         WHERE o.order_date BETWEEN '2026-08-01' AND '2026-08-31'
                         GROUP BY oi.p_id ORDER BY units DESC LIMIT 20)
            SELECT top.p_id, top.units, AVG(r.rating) AS avg_rating, COUNT(*) AS reviews
            FROM top JOIN {D}.product_reviews pr USING (p_id) JOIN {D}.review r USING (review_id)
            GROUP BY top.p_id, top.units ORDER BY top.units DESC""",
        f"""WITH top AS (SELECT p_id, SUM(units) AS units FROM {D}.mv_daily_demand
                         WHERE order_date BETWEEN '2026-08-01' AND '2026-08-31'
                         GROUP BY p_id ORDER BY units DESC LIMIT 20)
            SELECT top.p_id, top.units, AVG(r.rating) AS avg_rating, COUNT(*) AS reviews
            FROM top JOIN {D}.product_reviews pr USING (p_id) JOIN {D}.review_c r USING (review_id)
            GROUP BY top.p_id, top.units ORDER BY top.units DESC"""),
}
for name, (untuned, tuned) in QUESTIONS.items():
    a = measure("untuned", untuned, name)
    b = measure("tuned", tuned, name)
    log["queries"].append({"question": name, "untuned": a, "tuned": b,
                           "ratio": round(a["bytes_processed"] / max(b["bytes_processed"], 1), 1)})

# 8. The cap, seen to trip -------------------------------------------------------
small = 10 * 1024 * 1024
try:
    client.query(f"SELECT * FROM {D}.review",
                 job_config=bigquery.QueryJobConfig(use_query_cache=False,
                                                    maximum_bytes_billed=small)).result()
    log["cap"] = {"tripped": False}
except Exception as error:  # noqa: BLE001 - the error is the evidence
    log["cap"] = {"tripped": True, "cap_bytes": small, "query": f"SELECT * FROM {D}.review",
                  "error": str(error)[:600]}
print("cap:", log["cap"], flush=True)

# 9. Write the evidence ----------------------------------------------------------
RESULTS.mkdir(exist_ok=True)
(RESULTS / "l04_results.json").write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")
lines = [f"# Lesson 4 measurements, {log['run_at']}", "",
         "| Group | Variant | Bytes processed | Elapsed ms | Cache | Cost $ |", "|---|---|---:|---:|---|---:|"]
lines += [f"| {m['group']} | {m['label']} | {m['bytes_processed']:,} | {m['elapsed_ms']} | "
          f"{m['cache_hit']} | {m['cost_usd']:.7f} |" for m in log["measures"]]
(RESULTS / "l04_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"written {RESULTS / 'l04_results.json'}")
