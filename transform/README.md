# Transform (dbt)

Silver and gold, built by dbt on BigQuery from the bronze working set
(`ytno_warehouse`, lesson 4).

| Layer | Folder | Dataset | Materialised as |
|---|---|---|---|
| Silver | `models/staging/`, `models/intermediate/` | `ytno_silver` | views |
| Gold | `models/marts/` | `ytno_gold` | tables |

Why: [ADR-0005](../docs/adr/0005-materialisations.md). What is tested and why:
[acceptance criteria](../docs/acceptance-criteria.md).

## Run it

Needs Docker and `gcloud auth application-default login`. From the repository root:

```bash
bash transform/dbt.sh deps               # installs dbt_utils (pinned in package-lock.yml)
bash transform/dbt.sh build              # builds and tests every model, in order
bash transform/dbt.sh source freshness   # checks the bronze thresholds
bash transform/dbt.sh docs generate      # lineage, in target/
```

`dbt.sh` runs the course's pinned image `charlestng/dbt-bigquery:1.12.1` with
this folder and your Google credentials (read-only) mounted. Every query is
capped at 1 GiB (`profiles.yml`, ADR-0004).

In **L06** the dbt runner gets its Dockerfile here.
