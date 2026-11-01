"""Land the legacy CSV export in bronze as partitioned Parquet.

Bronze holds what arrived, unchanged (ADR-0002):
- every value is read as text, so phones keep their leading zero and the
  strings "NA", "None", "NULL" stay strings instead of becoming nulls;
- every column is kept, including the pandas index column "Unnamed: 0";
- no row is cleaned, deduplicated or dropped (the script checks the counts).

One exception, at the boundary and on purpose: the three secret columns
(customer.pwd, payment_details.card_no, payment_details.cvv) are never
written. A column dropped later would already be in bronze, and bronze is kept.

Layout (ADR-0002):
  bronze/legacy_csv/<table>/order_month=YYYY-MM/part-<ingest_date>-0.parquet
      for orders and order_items (order_items takes the month of its order)
  bronze/legacy_csv/payment/created_month=YYYY-MM/part-<ingest_date>-0.parquet
  bronze/legacy_csv/<table>/ingest_date=YYYY-MM-DD/part-0.parquet
      for every other table (a snapshot per export)

The ingest date is in every file name, so a later export never overwrites an
earlier one: the bucket only lets group members create objects, not replace them.

Usage:
  python ingestion/legacy_to_bronze.py --src ../legacy_csv --out ../bronze_out
  gcloud storage cp -r ../bronze_out/bronze gs://data-engineering-i2-ytno-bronze/
"""

import argparse
import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SECRET_COLUMNS = {
    "customer": ["pwd"],
    "payment_details": ["card_no", "cvv"],
}
COMPRESSION = "snappy"


def read_raw(path: Path) -> pd.DataFrame:
    """Read a CSV exactly as text: no type inference, no NA conversion."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)


def write(df: pd.DataFrame, folder: Path, filename: str) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, target, compression=COMPRESSION)
    return target.stat().st_size


def partition_key(name: str, df: pd.DataFrame, orders: pd.DataFrame):
    """Return (key name, Series of partition values) or None for snapshots."""
    if name == "orders":
        return "order_month", df["order_date"].str[:7]
    if name == "order_items":
        month = orders.set_index("order_id")["order_date"].str[:7]
        return "order_month", df["order_id"].map(month)
    if name == "payment":
        return "created_month", df["created_at"].str[:7]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ingest-date", default=dt.date.today().isoformat())
    args = parser.parse_args()

    root = args.out / "bronze" / "legacy_csv"
    orders = read_raw(args.src / "orders.csv")
    manifest = []

    for csv in sorted(args.src.glob("*.csv")):
        name = csv.stem
        df = read_raw(csv)
        rows_in = len(df)
        dropped = [c for c in SECRET_COLUMNS.get(name, []) if c in df.columns]
        df = df.drop(columns=dropped)

        key = partition_key(name, df, orders)
        files, size, rows_out = 0, 0, 0
        if key is None:
            folder = root / name / f"ingest_date={args.ingest_date}"
            size += write(df, folder, "part-0.parquet")
            files, rows_out = 1, len(df)
        else:
            key_name, values = key
            if values.isna().any() or (values == "").any():
                raise SystemExit(f"{name}: rows without a {key_name}")
            for value, part in df.groupby(values, sort=True):
                folder = root / name / f"{key_name}={value}"
                size += write(part, folder, f"part-{args.ingest_date}-0.parquet")
                files += 1
                rows_out += len(part)

        if rows_out != rows_in:
            raise SystemExit(f"{name}: {rows_in} rows read, {rows_out} written")

        manifest.append({
            "table": name,
            "rows": rows_in,
            "csv_bytes": csv.stat().st_size,
            "parquet_bytes": size,
            "objects": files,
            "partition_key": key[0] if key else "ingest_date",
            "secret_columns_excluded": dropped,
        })
        print(f"{name:20} {rows_in:>8} rows  {files:>4} objects  "
              f"{csv.stat().st_size:>11,} B csv  {size:>11,} B parquet"
              + (f"  excluded: {', '.join(dropped)}" if dropped else ""))

    (args.out / "manifest.json").write_text(json.dumps(
        {"ingest_date": args.ingest_date, "compression": COMPRESSION,
         "tables": manifest}, indent=2))
    total_csv = sum(t["csv_bytes"] for t in manifest)
    total_pq = sum(t["parquet_bytes"] for t in manifest)
    total_obj = sum(t["objects"] for t in manifest)
    print(f"\nTOTAL {len(manifest)} tables, {total_obj} objects, "
          f"{total_csv:,} B csv -> {total_pq:,} B parquet "
          f"({total_pq / total_csv:.2f})")


if __name__ == "__main__":
    main()
