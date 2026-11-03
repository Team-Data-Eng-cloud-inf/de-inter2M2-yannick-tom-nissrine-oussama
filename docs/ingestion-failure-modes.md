# Ingestion failure modes

What each of the three paths into bronze does when something goes wrong, and
where the credentials live. Built from the runs of 2026-11-01 and from lesson
3's exercise 1 (route 3).

The three paths:

| Path | Code | Mode | Delivery guarantee |
|---|---|---|---|
| **Connector** (7 tables) | `ingestion/sync_postgres.py` + `connection.yaml` | incremental on an identity key; `product` full refresh | at least once |
| **Extractor** (`orders`) | `ingestion/extract_orders.py` | incremental on `order_id` | at least once |
| **Stream consumer** (`clickstream`) | `ingestion/consume_clickstream.py` | streaming, batches of up to 1,000 or 300 s | at least once |

"At least once" everywhere for the same reason: data is written to bronze
first, and the position (cursor file, Kafka offset) is saved after. A crash in
between re-lands data; nothing is skipped. Silver deduplicates.

## Coverage

| Failure | Handled? | By what | What happens if it occurs |
|---|---|---|---|
| **New rows** | Yes | Cursor `> last value` on an identity column (`order_id`, `review_id`, `address_id`); Kafka offsets | Picked up on the next run. Measured: second connector run 2.5 min after the first brought 9 orders and 27 order lines, nothing else |
| **Updates** | **Only for `product`** | `product` is fully re-read each run | Every other table: an UPDATE does not move the identity cursor, so it is **never seen**. Exercise 1: after an UPDATE of order 223309, 0 rows arrived. A phone or address changed in `shipping_details` stays stale in bronze |
| **Deletes** | **No** | — | The row stays in bronze for ever; nothing marks it deleted. Exercise 1: only CDC saw the DELETE. Matters for GDPR erasure (lesson 10) |
| **Rows committed out of order** | **No** | — | Identity values are handed out at INSERT, not at COMMIT. If transaction A gets id 100 and commits after B (id 101) has been read, the cursor is already at 101 and row 100 is lost. Seen on 2026-11-01: an order committed between the `orders` and `order_items` reads, so the two cursors ended at 223530 and 223531. That one was caught on the next run because it was ahead, not behind |
| **Source database down** | Yes | `with_retries`: 6 attempts, waiting 1, 2, 4, 8, 16 s between them; each attempt itself times out after 5 s, on both `::1` and `127.0.0.1` | Tested on 2026-11-01 with `docker compose stop db`: 6 failed attempts, the delays as stated, then `giving up after 6 attempts` and a non-zero exit, about 1.5 min in all. The cursor is unchanged, so the next run starts where the last successful one ended. An outage longer than that fails the run; it does not lose data |
| **Kafka down** | Partly | The client reconnects on its own; the loop keeps polling and logs errors | Nothing is committed while nothing is read. If the consumer stays down longer than the topic's retention (**168 h or 256 MB**, from the company's `compose.yaml`), unread events are deleted by Kafka and **lost** |
| **Malformed event** | Yes | `clickstream.schema.json`, checked on every message; failures go to `bronze/_dlq/clickstream/` with the raw message, the reason, the time and the Kafka position | Tested on 2026-11-01: 3 broken events (not JSON; missing `event_time` and negative price; `schema_version` 99) landed in the DLQ at partition 1, offsets 3485–3487. The same batch wrote 940 valid events; the consumer did not stop |
| **Schema change, database** | Partly | Columns are read from the catalogue at each run | A **new column** lands automatically (files then differ in shape; silver must cope). A **dropped column** disappears without warning. A **renamed secret column** (`pwd` → `password`) would **not** be blocked: the block list is by name |
| **Schema change, events** | Rejected, not lost | `additionalProperties: false` and `schema_version` | A new field or version sends every event to the DLQ until the schema is updated. Replaying the DLQ afterwards needs a script we have not written |
| **Duplicate after a restart, consumer** | Yes, by design | Offsets committed after the write | Tested: killed after writing a batch of 50, before the commit; the restart re-read them. Bronze holds **exactly 50 redelivered events** (same Kafka partition and offset twice) |
| **Duplicate event ids from the producer** | **No** (found, not fixed) | — | The load generator draws `event_id` from a seeded random generator, so **every restart re-issues the same ids**. Measured: 396 `event_id`s appear at two different Kafka positions, e.g. one emitted 2026-10-27 16:30 and another 2026-11-01 22:14, on both sides of the generator's restart at 22:06:42. Deduplicating on `event_id` alone would delete 396 real events: silver must use (`event_id`, `emitted_at`) |
| **Duplicate after a restart, connector** | Yes, by design | Cursor saved after every file is uploaded | A crash mid-run re-lands that run's rows on the next run, under a new file name. Silver deduplicates on the table's key |
| **Cursor file lost** | **No** | — | `ingestion/state/` lives on one laptop. Lost, the next run re-reads the whole history: ~1.1 M rows duplicated |
| **Two runs at once** | **No** | — | Both read the same cursor and land the same rows. Lesson 7 runs one at a time |
| **Re-running an upload** | Yes | `if_generation_match=0` and the bucket's `objectCreator` role: no object can be overwritten | A retried upload either creates a new object or fails; it never replaces bronze |
| **Credential expires** | Yes for data, no for alerting | Nothing is committed or saved unless the upload succeeded | Uploads fail after their retries, the job exits with an error, cursor and offsets stay put; the next run with a valid credential catches up. Nobody is told: alerting is lesson 7 |
| **Full refresh grows bronze** | Accepted | — | `product` adds a full copy (42,858 rows, ~7 MB) at every run: 2 copies after 2 runs, 24 a day if run hourly |

## Where the credentials live

| Credential | Used by | Where it is | Who can read it | Not in the repository because |
|---|---|---|---|---|
| PostgreSQL user and password | connector, extractor | `.env` at the repository root, on the laptop running the jobs | That laptop's user | `.env` is in `.gitignore`; only `.env.example`, with an empty `PGPASSWORD`, is committed |
| Google Cloud access to the bucket | all three jobs, `check_bronze.py` | Application Default Credentials: `%APPDATA%\gcloud\application_default_credentials.json` (Windows), a refresh token for the person who ran `gcloud auth application-default login` | That laptop's user | It lives outside the repository; no key file was ever created |
| Kafka | consumer | None: the company's Kafka runs locally without authentication | — | — |

**Checked:** `git log --all -- .env '*credentials*.json' '*-key.json'` finds
nothing.

### Long-lived credentials to clean up

- **No service account key exists.** We cannot create service accounts in the
  project (see `infra/iam.md`), and the jobs run as their user.
- **The ADC refresh token** stays valid until revoked. To revoke it:
  `gcloud auth application-default revoke`.
- **No replication slot.** Route 3 uses no CDC. The slot created in exercise 1
  was dropped the same day (`slots left: 0`).
