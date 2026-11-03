"""Kafka consumer: topic `clickstream` -> bronze, as partitioned Parquet.

Delivery guarantee: **at least once.** A batch is written to bronze first and
its Kafka offsets are committed after; if the process dies between the two,
the next run re-reads and re-writes that batch. Nothing is lost, a batch can
be duplicated, and silver deduplicates on `event_id`. (Exercise 1 measured
exactly that: 200 duplicates, one batch, after a kill before the commit.)

Partitioning: by `event_date`, the UTC date of `event_time`, the shop's own
clock, which is also the clock of `orders.order_date`. `emitted_at` is when
the producer sent the event; it is kept as a column. See ADR-0003.

  bronze/clickstream/event_date=YYYY-MM-DD/part-<run>-<n>.parquet

Validation: every message is checked against `clickstream.schema.json` for its
`schema_version`. A message that is not JSON, has an unknown version or fails
the schema is not dropped and does not stop the flow: it goes to

  bronze/_dlq/clickstream/received_date=YYYY-MM-DD/part-<run>-<n>.parquet

with the raw message, the reason, when it was received and where it was in
Kafka, and its offset is committed with the batch like any other.

Configuration from the environment: KAFKA_BOOTSTRAP_SERVERS (default
localhost:9092), KAFKA_TOPIC (clickstream), KAFKA_GROUP_ID
(ytno-bronze-clickstream), BRONZE_BUCKET.

Usage:
  python ingestion/consume_clickstream.py                    # runs until Ctrl+C
  python ingestion/consume_clickstream.py --max-seconds 600  # bounded run
"""

import argparse
import datetime as dt
import json
import os
import signal
import sys
import time
from pathlib import Path

import pyarrow as pa
from confluent_kafka import Consumer, KafkaError
from jsonschema import Draft202012Validator, FormatChecker

from _bronze import Bronze, load_env, stamp, utc_now

SCHEMA_PATH = Path(__file__).resolve().parent / "clickstream.schema.json"

EVENT_SCHEMA = pa.schema([
    ("schema_version", pa.int64()),
    ("event_id", pa.string()),
    ("event_type", pa.string()),
    ("event_time", pa.string()),      # kept exactly as sent; typed in silver
    ("emitted_at", pa.string()),
    ("session_id", pa.string()),
    ("buyer_id", pa.string()),
    ("p_id", pa.string()),
    ("price", pa.float64()),
    ("qty", pa.int64()),
    ("order_id", pa.int64()),
    ("payment_method", pa.string()),
    ("amount", pa.float64()),
    ("currency", pa.string()),
    ("items", pa.list_(pa.struct([("p_id", pa.string()), ("qty", pa.int64()),
                                  ("price", pa.float64())]))),
    ("_kafka_partition", pa.int32()),
    ("_kafka_offset", pa.int64()),
    ("_received_at", pa.string()),
])

DLQ_SCHEMA = pa.schema([
    ("raw", pa.string()),
    ("reason", pa.string()),
    ("received_at", pa.string()),
    ("kafka_topic", pa.string()),
    ("kafka_partition", pa.int32()),
    ("kafka_offset", pa.int64()),
    ("kafka_key", pa.string()),
])


def load_validators() -> dict[int, Draft202012Validator]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return {1: Draft202012Validator(schema, format_checker=FormatChecker())}


def check(message_value: bytes, validators) -> tuple[dict | None, str | None]:
    """Return (event, None) if valid, (None, reason) if not."""
    try:
        event = json.loads(message_value)
    except (ValueError, UnicodeDecodeError) as error:
        return None, f"not JSON: {error}"
    if not isinstance(event, dict):
        return None, "not a JSON object"
    validator = validators.get(event.get("schema_version"))
    if validator is None:
        return None, f"unknown schema_version {event.get('schema_version')!r}"
    errors = sorted(validator.iter_errors(event), key=lambda e: list(e.path))
    if errors:
        return None, "; ".join(
            f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors[:5])
    for field in ("event_time", "emitted_at"):
        try:
            dt.datetime.fromisoformat(event[field].replace("Z", "+00:00"))
        except ValueError:
            return None, f"{field}: not an ISO 8601 timestamp: {event[field]!r}"
    return event, None


class Batch:
    def __init__(self) -> None:
        self.events: dict[str, list[dict]] = {}
        self.dlq: dict[str, list[dict]] = {}
        self.count = 0
        self.started = time.monotonic()

    def add_event(self, event: dict) -> None:
        self.events.setdefault(event["event_time"][:10], []).append(event)
        self.count += 1

    def add_dlq(self, row: dict) -> None:
        self.dlq.setdefault(row["received_at"][:10], []).append(row)
        self.count += 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--flush-seconds", type=float, default=300)
    parser.add_argument("--max-seconds", type=float, help="stop after this long")
    parser.add_argument("--crash-after-write", action="store_true",
                        help="test only: exit after writing the first batch, before committing")
    args = parser.parse_args()

    load_env()
    topic = os.environ.get("KAFKA_TOPIC", "clickstream")
    consumer = Consumer({
        "bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        "group.id": os.environ.get("KAFKA_GROUP_ID", "ytno-bronze-clickstream"),
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,       # we commit only after bronze has the batch
    })
    consumer.subscribe([topic])
    bronze = Bronze()
    validators = load_validators()
    run = stamp()
    files = 0
    totals = {"events": 0, "dlq": 0, "batches": 0}
    stop = {"now": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    deadline = time.monotonic() + args.max_seconds if args.max_seconds else None
    batch = Batch()

    def flush() -> None:
        nonlocal batch, files
        if batch.count == 0:
            return
        for day, rows in sorted(batch.events.items()):
            files += 1
            bronze.put_table(f"bronze/clickstream/event_date={day}/part-{run}-{files:05d}.parquet",
                             pa.Table.from_pylist(rows, schema=EVENT_SCHEMA))
            totals["events"] += len(rows)
        for day, rows in sorted(batch.dlq.items()):
            files += 1
            bronze.put_table(f"bronze/_dlq/clickstream/received_date={day}/part-{run}-{files:05d}.parquet",
                             pa.Table.from_pylist(rows, schema=DLQ_SCHEMA))
            totals["dlq"] += len(rows)
        if args.crash_after_write:
            print(f"--crash-after-write: exiting with {batch.count} messages written, "
                  "offsets NOT committed", flush=True)
            os._exit(1)
        consumer.commit(asynchronous=False)  # only now are these offsets "done"
        totals["batches"] += 1
        print(f"{utc_now().isoformat()} committed batch {totals['batches']}: "
              f"{sum(map(len, batch.events.values()))} events, "
              f"{sum(map(len, batch.dlq.values()))} to DLQ", flush=True)
        batch = Batch()

    try:
        while not stop["now"] and (deadline is None or time.monotonic() < deadline):
            msg = consumer.poll(1.0)
            if msg is not None:
                if msg.error():
                    if msg.error().code() != KafkaError._PARTITION_EOF:
                        print(f"kafka error: {msg.error()}", file=sys.stderr, flush=True)
                    continue
                received = utc_now().isoformat()
                event, reason = check(msg.value(), validators)
                if event is None:
                    batch.add_dlq({
                        "raw": msg.value().decode("utf-8", errors="replace"),
                        "reason": reason, "received_at": received,
                        "kafka_topic": msg.topic(), "kafka_partition": msg.partition(),
                        "kafka_offset": msg.offset(),
                        "kafka_key": msg.key().decode("utf-8", errors="replace") if msg.key() else None,
                    })
                else:
                    event.update(_kafka_partition=msg.partition(), _kafka_offset=msg.offset(),
                                 _received_at=received)
                    batch.add_event(event)
            if batch.count >= args.batch_size or (
                    batch.count and time.monotonic() - batch.started >= args.flush_seconds):
                flush()
        flush()
    finally:
        consumer.close()
        print(json.dumps({"run": run, **totals, "files": files}), flush=True)


if __name__ == "__main__":
    main()
