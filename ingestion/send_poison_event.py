"""Test the dead letter queue: send three malformed events to `clickstream`.

1. not JSON at all
2. valid JSON, but `event_time` is missing and `price` is negative
3. an unknown `schema_version`

Each must land in bronze/_dlq/clickstream/ with its reason, while the
consumer keeps running and the good events around them still land in bronze.

Usage:  python ingestion/send_poison_event.py
"""

import json
import os
import uuid

from confluent_kafka import Producer

from _bronze import load_env, utc_now

load_env()
producer = Producer({"bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")})
topic = os.environ.get("KAFKA_TOPIC", "clickstream")
now = utc_now().isoformat().replace("+00:00", "Z")
base = {"schema_version": 1, "event_id": str(uuid.uuid4()), "event_type": "product_viewed",
        "event_time": now, "emitted_at": now, "session_id": str(uuid.uuid4()),
        "buyer_id": "DLQ-TEST", "p_id": "B000TEST00", "price": 9.99}

poison = [
    b'{"schema_version": 1, "event_type": "product_viewed", broken',
    json.dumps({**{k: v for k, v in base.items() if k != "event_time"}, "price": -5}).encode(),
    json.dumps({**base, "event_id": str(uuid.uuid4()), "schema_version": 99}).encode(),
]
for value in poison:
    producer.produce(topic, key=b"DLQ-TEST", value=value)
producer.flush(10)
print(f"sent {len(poison)} malformed events to {topic} at {now}")
