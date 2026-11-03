"""Read bronze back and report what is really there (evidence for the docs).

- clickstream: files, rows, distinct event_id, duplicates
- DLQ: every rejected message with its reason
- postgres streams: files and rows per table, and that no blocked column exists

Usage:  python ingestion/check_bronze.py
"""

import collections
import io
import json

import pyarrow.parquet as pq
from google.cloud import storage

from _bronze import load_env, require

load_env()
bucket = storage.Client().bucket(require("BRONZE_BUCKET"))


def tables(prefix):
    for blob in bucket.list_blobs(prefix=prefix):
        if blob.name.endswith(".parquet"):
            yield blob.name, pq.read_table(io.BytesIO(blob.download_as_bytes()))


report = {}

rows, files = [], 0
for name, t in tables("bronze/clickstream/"):
    files += 1
    rows += t.select(["event_id", "_kafka_partition", "_kafka_offset",
                      "emitted_at", "event_type"]).to_pylist()
ids = collections.Counter(r["event_id"] for r in rows)
positions = collections.Counter((r["_kafka_partition"], r["_kafka_offset"]) for r in rows)
# Same Kafka position twice: the consumer delivered one message twice.
redelivered = sum(n - 1 for n in positions.values() if n > 1)
# Same event_id at different Kafka positions: the producer sent two messages with one id.
by_id = collections.defaultdict(set)
for r in rows:
    by_id[r["event_id"]].add((r["_kafka_partition"], r["_kafka_offset"]))
collisions = {i: p for i, p in by_id.items() if len(p) > 1}
example = next(iter(collisions), None)
report["clickstream"] = {
    "files": files, "rows": len(rows),
    "distinct_event_id": len(ids),
    "distinct_kafka_position": len(positions),
    "duplicates_by_event_id": len(rows) - len(ids),
    "redelivered_same_kafka_position": redelivered,
    "event_ids_at_several_kafka_positions": len(collisions),
    "example_collision": None if example is None else [
        {k: r[k] for k in ("_kafka_partition", "_kafka_offset", "emitted_at", "event_type")}
        for r in rows if r["event_id"] == example],
    "emitted_at_range": [min(r["emitted_at"] for r in rows), max(r["emitted_at"] for r in rows)]
    if rows else None,
}

dlq = []
for name, t in tables("bronze/_dlq/clickstream/"):
    for row in t.to_pylist():
        dlq.append({"object": name, "reason": row["reason"], "received_at": row["received_at"],
                    "kafka": f"{row['kafka_partition']}:{row['kafka_offset']}",
                    "raw": row["raw"][:80]})
report["dlq"] = dlq

blocked = {"pwd", "card_no", "cvv"}
pg = collections.defaultdict(lambda: {"files": 0, "rows": 0})
leaks = []
for name, t in tables("bronze/postgres/"):
    table = name.split("/")[2]
    pg[table]["files"] += 1
    pg[table]["rows"] += t.num_rows
    leaks += [f"{name}: {c}" for c in t.column_names if c in blocked]
report["postgres"] = dict(pg)
report["blocked_columns_found"] = leaks

print(json.dumps(report, indent=2))
