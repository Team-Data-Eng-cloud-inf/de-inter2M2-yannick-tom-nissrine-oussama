"""Route 3 connector: sync the streams of connection.yaml into bronze.

Runs every stream declared in `connection.yaml` with the extractor of
`extract_orders.py`. Before reading anything it checks that no stream can
select a blocked column (`customer.pwd`, `payment_details.card_no`,
`payment_details.cvv`): the exclusion is enforced at the source, for every
stream, and visible in one committed file.

Delivery guarantee: at least once, per stream (see extract_orders.py).

Usage:
  python ingestion/sync_postgres.py [--only orders,order_items]
  python ingestion/sync_postgres.py --every 3600     # repeat every hour, unattended
"""

import argparse
import json
import time
from pathlib import Path

import yaml

from _bronze import Bronze, load_env, utc_now
from extract_orders import BLOCKED, connect, extract_stream

CONFIG = Path(__file__).resolve().parent / "connection.yaml"


def check_blocked(config: dict) -> None:
    declared = {t: set(c) for t, c in config["blocked_columns"].items()}
    if declared != BLOCKED:
        raise SystemExit(f"connection.yaml blocked_columns {declared} differ from the code {BLOCKED}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated streams to run")
    parser.add_argument("--every", type=float, help="repeat every N seconds until stopped")
    args = parser.parse_args()
    while True:
        sync(args.only)
        if not args.every:
            break
        time.sleep(args.every)


def sync(only: str | None) -> None:
    load_env()
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    check_blocked(config)
    streams = config["streams"]
    if only:
        streams = {k: v for k, v in streams.items() if k in only.split(",")}

    bronze = Bronze()
    run_at = utc_now()
    report = []
    with connect() as conn:
        for table, spec in streams.items():
            summary = extract_stream(conn, bronze, table, spec, run_at)
            leaked = BLOCKED.get(table, set()) & set(summary["columns"])
            assert not leaked, f"{table} selected blocked columns {leaked}"
            report.append(summary)
            print(f"{table:18} {spec['mode']:13} {summary['rows']:>8} rows  "
                  f"{summary['files']:>3} files  after={summary['cursor_before']}", flush=True)
    print(json.dumps({"run_at": run_at.isoformat(),
                      "streams": [{k: v for k, v in s.items() if k != 'columns'} for s in report]}))


if __name__ == "__main__":
    main()
