"""Albert's Marketplace, every day: bronze -> warehouse -> silver and gold.

Lesson 7. This file only describes the structure: each task runs one of the
group's images (lesson 6). No pandas, no query at import time.
"""
import datetime as dt
import os

import pendulum
import requests
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import DAG, Variable
from docker.types import Mount

# The images the group published in lesson 6 (tag from scripts/images-in-use.txt).
REGISTRY = "europe-west1-docker.pkg.dev/data-engineering-i2/dataeng"
TAG = "2026-11-02-d5b428a"

PROJECT = "data-engineering-i2"
BUCKET = "data-engineering-i2-ytno-bronze"
WAREHOUSE = "ytno_warehouse"
# The seven streams the connector lands (ingestion/connection.yaml).
TABLES = "orders order_items review product_reviews product customer_shipping shipping_details"

# The day a run covers, from the run and never from the clock. A run triggered
# without a logical date (Airflow 3: `airflow dags trigger` with no date) has no
# data interval, and `{{ data_interval_start | ds }}` alone failed to render
# (2026-11-06): fall back to the moment the run was created.
RUN_DAY = "{{ (data_interval_start | default(dag_run.run_after, true)) | ds }}"

# The company's stack (albert-marketplace) runs on this Docker network;
# inside it the database is `db` and Kafka is `kafka:9092`.
SHOP_NETWORK = "albert-marketplace_default"

# Paths on the HOST machine: Airflow asks the host's Docker to start the containers.
HOST_DIR = os.environ["HOST_DIR"]
GCLOUD_DIR = os.environ["GCLOUD_DIR"]
REPO_DIR = os.environ["REPO_DIR"]

# Google credentials, read-only, where the images' "app" user looks for them.
gcloud = Mount(source=GCLOUD_DIR, target="/home/app/.config/gcloud",
               type="bind", read_only=True)
# The same credentials for the cloud-sdk image, which copies them before use
# (gcloud writes to its config folder, so it cannot use a read-only one directly).
gcloud_ro = Mount(source=GCLOUD_DIR, target="/gcloud-ro",
                  type="bind", read_only=True)
# The cursors live on the host, so they survive the container. Without
# this mount every run starts from zero and re-lands the whole history.
state = Mount(source=f"{HOST_DIR}/state/ingestion", target="/app/ingestion/state",
              type="bind")
# The dbt project from the repository, read-only, over the copy baked into the
# image: the DAG runs the models and tests that are committed, including the
# lesson 7 gate (the relationships test on stg_order_items.p_id, in
# transform/models/staging/_staging.yml).
# Tagged schemas (lesson 10, docs/governance.md), read-only. A load with
# --replace takes its schema from the Parquet file, which has no policy tag, so
# every run would silently remove the column protection; load_warehouse puts
# these schemas back right after the loads.
schemas = Mount(source=f"{REPO_DIR}/governance/schemas", target="/schemas",
                type="bind", read_only=True)
dbt_models = Mount(source=f"{REPO_DIR}/transform/models", target="/app/models",
                   type="bind", read_only=True)
dbt_tests = Mount(source=f"{REPO_DIR}/transform/tests", target="/app/tests",
                  type="bind", read_only=True)

# bronze (Parquet in the bucket) -> BigQuery, one table per stream.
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
# Lesson 10: put the policy tags back (see the `schemas` mount). Between the
# load and this line, a few seconds, the columns are untagged.
for f in /schemas/*.json; do
  t="$(basename "$f" .json)"
  bq --project_id={PROJECT} update --schema "$f" "{PROJECT}:{WAREHOUSE}.$t"
  # No tag back means grep finds nothing, which fails the task under pipefail:
  # a protection that silently disappeared becomes an alert instead.
  n=$(bq --project_id={PROJECT} show --schema --format=json "{PROJECT}:{WAREHOUSE}.$t" | grep -o '"policyTags"' | wc -l)
  echo "$t: $n tagged columns"
done
"""

# Where a failed task is reported (lesson 7, deliverable 3):
# 1. the Discord server ytno-pipeline, through a webhook whose URL is the
#    Airflow Variable discord_webhook (a secret: never in this file);
# 2. always, a line in C:\de\l07\logs\alerts\failures.log on the host, so the
#    alert survives if Discord is down.
ALERT_FILE = "/opt/airflow/logs/alerts/failures.log"


def notify_failure(context):
    """Called once, when a task has failed for the last time, not on each retry."""
    ti = context["task_instance"]
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    error = repr(context.get("exception"))[:300]
    line = (f"{now} FAILED dag={ti.dag_id} task={ti.task_id} "
            f"run={ti.run_id} try={ti.try_number} error={error}\n")

    os.makedirs(os.path.dirname(ALERT_FILE), exist_ok=True)
    with open(ALERT_FILE, "a", encoding="utf-8") as f:
        f.write(line)
    print("ALERT " + line, flush=True)

    try:
        url = Variable.get("discord_webhook")
        message = (f"🔴 **{ti.dag_id} / {ti.task_id}** failed after {ti.try_number} tries\n"
                   f"run: `{ti.run_id}`\nerror: `{error}`\n"
                   f"What to do: docs/runbooks/failed-run.md")
        requests.post(url, json={"content": message}, timeout=10).raise_for_status()
    except Exception as exc:  # the file above already holds the alert
        print(f"ALERT not sent to Discord: {exc}", flush=True)


with DAG(
    dag_id="ytno_daily",
    schedule="@daily",
    start_date=pendulum.datetime(2026, 11, 1, tz="UTC"),
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": dt.timedelta(minutes=5),
        # Fires after the LAST attempt only. on_retry_callback would fire on
        # every attempt and teach everyone to ignore the alerts.
        "on_failure_callback": notify_failure,
    },
    tags=["ytno", "l07"],
) as dag:

    # PostgreSQL -> bronze, the seven streams of connection.yaml.
    ingest_postgres = DockerOperator(
        task_id="ingest_postgres",
        image=f"{REGISTRY}/ytno-ingestion:{TAG}",
        command=["ingestion/sync_postgres.py"],
        network_mode=SHOP_NETWORK,
        environment={
            "PGHOST": "db",
            "PGPORT": "5432",
            "PGDATABASE": "marketplace",
            "PGUSER": "postgres",
            # From an Airflow Variable, never from this file.
            "PGPASSWORD": "{{ var.value.pg_password }}",
            "GCP_PROJECT_ID": PROJECT,
            "BRONZE_BUCKET": BUCKET,
            # The period comes from the run, not the clock. The connector does
            # not use it yet: it reads "everything after the cursor".
            "RUN_DAY": RUN_DAY,
        },
        mounts=[gcloud, state],
        auto_remove="success",
        mount_tmp_dir=False,
    )

    # Kafka clickstream -> bronze, bounded to 5 minutes so the run ends.
    # The consumer commits its Kafka offsets only after bronze has the batch
    # (at least once), so its position lives in Kafka, not in a file.
    ingest_clickstream = DockerOperator(
        task_id="ingest_clickstream",
        image=f"{REGISTRY}/ytno-ingestion:{TAG}",
        command=["ingestion/consume_clickstream.py",
                 "--max-seconds", "300", "--flush-seconds", "60"],
        network_mode=SHOP_NETWORK,
        environment={
            "KAFKA_BOOTSTRAP_SERVERS": "kafka:9092",
            "KAFKA_TOPIC": "clickstream",
            "KAFKA_GROUP_ID": "ytno-bronze-clickstream",
            "GCP_PROJECT_ID": PROJECT,
            "BRONZE_BUCKET": BUCKET,
            "RUN_DAY": RUN_DAY,
        },
        mounts=[gcloud],
        auto_remove="success",
        mount_tmp_dir=False,
    )

    load_warehouse = DockerOperator(
        task_id="load_warehouse",
        image="google/cloud-sdk:slim",
        entrypoint="/bin/bash",
        command=["-c", LOAD],
        mounts=[gcloud_ro, schemas],
        auto_remove="success",
        mount_tmp_dir=False,
    )

    # The quality gate, in two steps. One `dbt build` was an alarm, not a lock:
    # a relationships test reads two models, and dbt skips nothing downstream
    # when it fails, so the marts were rebuilt with the bad row (fire drills,
    # 2026-11-06, docs/orchestration.md). Splitting the build lets Airflow do
    # the locking: gold is only rebuilt when every silver test passed.
    dbt_common = dict(
        image=f"{REGISTRY}/ytno-dbt:{TAG}",
        mounts=[gcloud, dbt_models, dbt_tests],
        # A failed data test fails the same way 5 minutes later (fire drill:
        # 4 identical attempts, 23 minutes before the alert). dbt already
        # retries a failed BigQuery job itself (profiles.yml, job_retries).
        retries=0,
        auto_remove="success",
        mount_tmp_dir=False,
    )

    # Sources, staging and intermediate models, with their tests.
    dbt_silver = DockerOperator(
        task_id="dbt_silver",
        command=["build", "--select", "source:bronze",
                 "path:models/staging", "path:models/intermediate"],
        **dbt_common,
    )

    # The marts and their tests. Default trigger rule (all_success): if
    # dbt_silver failed, this does not run and gold keeps its last good build.
    dbt_gold = DockerOperator(
        task_id="dbt_gold",
        command=["build", "--select", "path:models/marts"],
        **dbt_common,
    )

    # Both ingestions run at the same time; the load waits for both.
    [ingest_postgres, ingest_clickstream] >> load_warehouse >> dbt_silver >> dbt_gold