# Orchestration

The Airflow DAG that runs the pipeline every day (lesson 7):
`dags/ytno_daily.py`. What it does, why a rerun is safe, the fire drills and
the back-fill: [docs/orchestration.md](../docs/orchestration.md). When it
fails: [docs/runbooks/failed-run.md](../docs/runbooks/failed-run.md).

```
[ingest_postgres, ingest_clickstream] >> load_warehouse >> dbt_silver >> dbt_gold
```

## Run it

Airflow 3.3.2 runs locally from the course's setup (seven containers, folder
`C:\de\l07`, UI on http://localhost:8080). On top of the course files:

- `.env` holds `HOST_DIR`, `GCLOUD_DIR` and `REPO_DIR` (this repository's path
  on the host, for the dbt mounts);
- `docker-compose.override.yaml` passes those three to the Airflow services
  and mounts this folder's `dags/` as Airflow's `dags/`;
- two Airflow Variables, never in this repository:
  `pg_password` (the shop's database) and `discord_webhook` (the alert);
- the ingestion cursors in `C:\de\l07\state\ingestion\`, one JSON file per
  stream, seeded from the highest key already in bronze.

```bash
docker compose exec airflow-scheduler airflow variables set pg_password <password>
docker compose exec airflow-scheduler airflow variables set discord_webhook "<url>"
```

The company stack (`albert-marketplace`) must be running: the ingestion
tasks join its Docker network `albert-marketplace_default`.
