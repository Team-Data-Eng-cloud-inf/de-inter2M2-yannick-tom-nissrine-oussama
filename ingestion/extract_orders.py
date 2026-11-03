"""Hand-written incremental extractor: PostgreSQL `orders` -> bronze.

Plain SQL through psycopg 3, no ORM, no framework (ADR-0003).

- Incremental: reads rows with `order_id` greater than the last one landed.
  `order_id` is an identity column, so it only grows, and it is unique, so
  `>` loses no row that shares the cursor value. (In exercise 1 a cursor on
  `order_date` with `>` would lose same-day orders, and with `>=` re-read them.)
- The cursor survives a restart: `ingestion/state/orders.json`, written only
  after every file of the run is in bronze.
- Credentials come from the environment (PGHOST, PGPORT, PGDATABASE, PGUSER,
  PGPASSWORD; see .env.example), never from this file.
- A connection failure is retried after 1, 2, 4, 8 and 16 s, then the job
  gives up with an error.

Delivery guarantee: at least once. Files are written, then the cursor is
saved; a crash in between re-lands that batch on the next run, and silver
deduplicates on `order_id`. UPDATEs and DELETEs are never seen.

Usage:  python ingestion/extract_orders.py
"""

import datetime as dt
import decimal

import psycopg
import pyarrow as pa
from psycopg.rows import dict_row

from _bronze import Bronze, load_env, read_state, require, stamp, utc_now, with_retries, write_state

PREFIX = "bronze/postgres"
BLOCKED = {"customer": {"pwd"}, "payment_details": {"card_no", "cvv"}}


def connect() -> psycopg.Connection:
    # psycopg reads PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD itself.
    require("PGHOST")
    require("PGPASSWORD")
    return with_retries(lambda: psycopg.connect(connect_timeout=5), "connect to PostgreSQL")


def columns(conn: psycopg.Connection, table: str, exclude: set[str]) -> list[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
        (table,),
    ).fetchall()
    if not rows:
        raise SystemExit(f"table {table} not found")
    names = [r[0] for r in rows]
    blocked = BLOCKED.get(table, set()) | exclude
    return [c for c in names if c not in blocked]


def to_arrow(rows: list[dict]) -> pa.Table:
    """Keep values as the source gives them; numerics as exact text."""
    def clean(v):
        return str(v) if isinstance(v, decimal.Decimal) else v
    return pa.Table.from_pylist([{k: clean(v) for k, v in r.items()} for r in rows])


def build_query(table: str, cols: list[str], cursor: str | None, partition: str):
    select = ", ".join(f"t.{c}" for c in cols)
    if partition == "order_month" and table == "orders":
        part = "to_char(t.order_date, 'YYYY-MM')"
        source = "orders t"
    elif partition == "order_month":
        part = "to_char(o.order_date, 'YYYY-MM')"
        source = f"{table} t JOIN orders o ON o.order_id = t.order_id"
    else:
        part = "NULL"
        source = f"{table} t"
    sql = f"SELECT {select}, {part} AS _partition FROM {source}"
    if cursor:
        sql += f" WHERE t.{cursor} > %(after)s ORDER BY t.{cursor}"
    return sql


def extract_stream(conn, bronze: Bronze, table: str, spec: dict, run_at: dt.datetime) -> dict:
    """Extract one stream; return a summary. Saves the cursor last."""
    mode, cursor, partition = spec["mode"], spec.get("cursor"), spec["partition"]
    state = read_state(table) if mode == "incremental" else {}
    after = state.get("cursor")
    cols = columns(conn, table, set(spec.get("exclude", [])))
    sql = build_query(table, cols, cursor if mode == "incremental" else None, partition)

    with conn.cursor(row_factory=dict_row) as cur:
        if "%(after)s" in sql:
            cur.execute(sql, {"after": after if after is not None else -1})
        else:
            cur.execute(sql)
        rows = cur.fetchall()

    extracted_at = run_at.isoformat()
    groups: dict[str, list[dict]] = {}
    for row in rows:
        key = row.pop("_partition") or run_at.date().isoformat()
        row["_extracted_at"] = extracted_at
        groups.setdefault(key, []).append(row)

    written = []
    for value, part_rows in sorted(groups.items()):
        name = f"{PREFIX}/{table}/{partition}={value}/part-{stamp(run_at)}.parquet"
        written.append(bronze.put_table(name, to_arrow(part_rows)))

    if mode == "incremental" and rows:
        write_state(table, {"cursor": max(r[cursor] for r in rows),
                            "updated_at": extracted_at, "rows_last_run": len(rows)})
    return {"table": table, "mode": mode, "cursor_before": after,
            "rows": len(rows), "files": len(written), "columns": cols}


def main() -> None:
    load_env()
    bronze = Bronze()
    with connect() as conn:
        summary = extract_stream(
            conn, bronze, "orders",
            {"mode": "incremental", "cursor": "order_id", "partition": "order_month"},
            utc_now())
    print(f"orders: {summary['rows']} rows after order_id {summary['cursor_before']}, "
          f"{summary['files']} files")


if __name__ == "__main__":
    main()
