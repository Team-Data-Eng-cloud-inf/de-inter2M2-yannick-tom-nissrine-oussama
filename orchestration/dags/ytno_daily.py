"""Albert's Marketplace, every day: bronze -> warehouse -> silver and gold.

Lesson 7. This file only describes the structure: each task runs one of the
group's images (lesson 6). No pandas, no query at import time.
"""
import datetime as dt
import os

import pendulum
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG
from docker.types import Mount

# The images the group published in lesson 6 (tag from scripts/images-in-use.txt).
REGISTRY = "europe-west1-docker.pkg.dev/data-engineering-i2/dataeng"
TAG = "2026-11-02-d5b428a"

PROJECT = "data-engineering-i2"                      # NEW
BUCKET = "data-engineering-i2-ytno-bronze"           # NEW
WAREHOUSE = "ytno_warehouse"                         # NEW
# The seven streams the connector lands (ingestion/connection.yaml).  # NEW
TABLES = "orders order_items review product_reviews product customer_shipping shipping_details"

# Paths on the HOST machine: Airflow asks the host's Docker to start the containers.
GCLOUD_DIR = os.environ["GCLOUD_DIR"]

# Google credentials, read-only, where the images' "app" user looks for them.
gcloud = Mount(source=GCLOUD_DIR, target="/home/app/.config/gcloud",
               type="bind", read_only=True)
# NEW: the same credentials for the cloud-sdk image, which copies them before use
# (gcloud writes to its config folder, so it cannot use a read-only one directly).
gcloud_ro = Mount(source=GCLOUD_DIR, target="/gcloud-ro",
                  type="bind", read_only=True)

# NEW: bronze (Parquet in the bucket) -> BigQuery, one table per stream.
# --replace = WRITE_TRUNCATE: the table becomes exactly what bronze holds,
# so running this twice leaves the same rows as running it once.
LOAD = f"""
set -euo pipefail
mkdir -p /root/.config/gcloud && cp -r /gcloud-ro/. /root/.config/gcloud/
for t in {TABLES}; do
  prefix="gs://{BUCKET}/bronze/postgres/$t"
  bq --project_id={PROJECT} --location=europe-west1 load --replace \\
     --source_format=PARQUET \\
     --hive_partitioning_mode=AUTO \\
     --hive_partitioning_source_uri_prefix="$prefix/" \\
     "{WAREHOUSE}.$t" "$prefix/*"
  bq --project_id={PROJECT} --location=europe-west1 query --nouse_legacy_sql --format=csv \\
     "SELECT '$t' AS table_name, COUNT(*) AS n_rows FROM {WAREHOUSE}.$t"
done
"""

with DAG(
    dag_id="ytno_daily",
    schedule="@daily",
    start_date=pendulum.datetime(2026, 11, 1, tz="UTC"),
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": dt.timedelta(minutes=5),
    },
    tags=["ytno", "l07"],
) as dag:

    # NEW
    load_warehouse = DockerOperator(
        task_id="load_warehouse",
        image="google/cloud-sdk:slim",
        entrypoint="/bin/bash",
        command=["-c", LOAD],
        mounts=[gcloud_ro],
        auto_remove="success",
        mount_tmp_dir=False,
    )

    # Silver and gold, built and tested. If a test fails, dbt skips everything
    # downstream of it: this task is also the quality gate.
    dbt_build = DockerOperator(
        task_id="dbt_build",
        image=f"{REGISTRY}/ytno-dbt:{TAG}",
        command="build",
        mounts=[gcloud],
        auto_remove="success",
        mount_tmp_dir=False,
    )

    load_warehouse >> dbt_build    # NEW: dbt only reads what the load just wrote