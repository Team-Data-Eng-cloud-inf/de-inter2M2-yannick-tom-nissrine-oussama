# Ingestion

The paths that bring Albert's Marketplace's data into bronze
(`gs://data-engineering-i2-ytno-bronze`). Why each one works the way it does:
[ADR-0002](../docs/adr/0002-bronze-layout.md) (layout),
[ADR-0003](../docs/adr/0003-ingestion-modes.md) (modes); what each one loses
or duplicates: [failure modes](../docs/ingestion-failure-modes.md).

| File | What it does | Lesson |
|---|---|---|
| `legacy_to_bronze.py` | One-off load of the legacy CSV export, text-exact | L02 |
| `connection.yaml` | **The connector, as a file** (route 3): streams, modes, cursors, blocked columns | L03 |
| `sync_postgres.py` | Runs `connection.yaml`: 7 tables from PostgreSQL | L03 |
| `extract_orders.py` | The hand-written incremental extractor for `orders` | L03 |
| `consume_clickstream.py` | Kafka `clickstream` → partitioned Parquet, DLQ for invalid events | L03 |
| `clickstream.schema.json` | The event's JSON Schema, enforced by the consumer | L03 |
| `send_poison_event.py` | Sends 3 malformed events, to test the DLQ | L03 |
| `check_bronze.py` | Reads bronze back: counts, duplicates, DLQ, blocked columns | L03 |
| `_bronze.py` | Shared: `.env` loading, retries, create-only writes to the bucket | L03 |
| `requirements.txt` | Pinned dependencies | L03 |
| `state/` | Cursors, one JSON file per stream. **Local, git-ignored** | L03 |

## Run it

Needs: the company stack running (`docker compose up -d` in
`albert-marketplace`), Python 3.12+, and `gcloud`.

```bash
pip install -r ingestion/requirements.txt
gcloud auth application-default login     # Google credentials for Python, no key file
cp .env.example .env                       # then set PGPASSWORD
python ingestion/sync_postgres.py          # connector, once
python ingestion/sync_postgres.py --every 3600            # connector, unattended
python ingestion/consume_clickstream.py   # consumer, until Ctrl+C
python ingestion/check_bronze.py           # what is really in the bucket
```

Dry run without the cloud: set `BRONZE_LOCAL_DIR=../bronze_dryrun` in `.env`.

In **L06** each job gets its Dockerfile here.
