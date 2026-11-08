"""Lesson 10: erase one buyer, and prove where they still are.

  python governance/erasure.py pick                # choose a test buyer, print only their hash
  python governance/erasure.py request <id|pick>   # add sha256(id) to the erasure list (dbt model)
  python governance/erasure.py trace <hash>        # every place the person appears, counted
  python governance/erasure.py bronze <hash>       # the bronze objects that hold them

Everything is read-only except `request`, which edits
transform/models/staging/erasure_requests.sql. The buyer_id itself is never
printed or written to a file: only its SHA-256, which is what the erasure list
and the runbook record (docs/runbooks/erasure.md).
"""

import datetime
import re
import sys
from pathlib import Path

from google.cloud import bigquery

PROJECT = "data-engineering-i2"
W, S, G = "ytno_warehouse", "ytno_silver", "ytno_gold"
LIST = Path(__file__).resolve().parent.parent / "transform/models/staging/erasure_requests.sql"
bq = bigquery.Client(project=PROJECT)


def q(sql, **params):
    cfg = bigquery.QueryJobConfig(
        maximum_bytes_billed=1024**3, use_query_cache=False,
        labels={"team": "ytno", "pipeline": "governance", "environment": "lab", "layer": "ops"},
        query_parameters=[bigquery.ScalarQueryParameter(k, "STRING", v) for k, v in params.items()])
    return list(bq.query(sql, job_config=cfg).result())


H = "to_hex(sha256({}))"


def pick():
    """A buyer present in every kind of place: orders, a review, an address."""
    r = q(f"""
      SELECT o.buyer_id FROM `{PROJECT}.{W}.orders` o
      JOIN `{PROJECT}.{W}.review` r USING (buyer_id)
      JOIN `{PROJECT}.{W}.customer_shipping` cs ON cs.c_id = o.buyer_id
      GROUP BY 1 HAVING COUNT(DISTINCT o.order_id) >= 2
      ORDER BY {H.format('o.buyer_id')} LIMIT 1""")
    return r[0].buyer_id


def request(buyer_id):
    h = q(f"SELECT {H.format('@b')} AS h", b=buyer_id)[0].h
    s = LIST.read_text(encoding="utf-8")
    if h in s:
        print(f"already requested: {h}")
        return h
    rows = re.findall(r"^    \('[0-9a-f]{64}', date '[0-9-]+'\),?$", s, flags=re.M)
    line = f"    ('{h}', date '{datetime.date.today()}')"
    if rows:  # the previous last line gets its comma
        s = s.replace(rows[-1], rows[-1].rstrip(",") + ",", 1)
        s = s.replace(rows[-1].rstrip(",") + ",", rows[-1].rstrip(",") + ",\n" + line, 1)
    else:
        s = s.replace("    -- ERASURE_REQUESTS (one line per request, kept in this order)\n",
                      "    -- ERASURE_REQUESTS (one line per request, kept in this order)\n" + line + "\n")
    LIST.write_text(s, encoding="utf-8", newline="\n")
    print(f"requested: {h}  ->  {LIST.name}")
    return h


PLACES = [
    # (layer, place, SQL counting the person's rows; @h is the hash)
    ("warehouse", f"{W}.orders (buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h"),
    ("warehouse", f"{W}.order_items (their order_ids)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.order_items` WHERE order_id IN (SELECT order_id FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h)"),
    ("warehouse", f"{W}.review (buyer_id, free text)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.review` WHERE {H.format('buyer_id')} = @h"),
    ("warehouse", f"{W}.customer_shipping (c_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.customer_shipping` WHERE {H.format('c_id')} = @h"),
    ("warehouse", f"{W}.shipping_details (their address_ids)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.shipping_details` WHERE address_id IN (SELECT address_id FROM `{PROJECT}.{W}.customer_shipping` WHERE {H.format('c_id')} = @h)"),
    ("warehouse, lesson 4 copy", f"{W}.orders_p", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.orders_p` WHERE {H.format('buyer_id')} = @h"),
    ("warehouse, lesson 4 copy", f"{W}.orders_pd", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.orders_pd` WHERE {H.format('buyer_id')} = @h"),
    ("warehouse, lesson 4 copy", f"{W}.review_c", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.review_c` WHERE {H.format('buyer_id')} = @h"),
    ("bronze via external table", f"{W}.ext_clickstream (buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{W}.ext_clickstream` WHERE {H.format('buyer_id')} = @h"),
    ("silver", f"{S}.stg_orders (buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.stg_orders` WHERE {H.format('buyer_id')} = @h"),
    ("silver", f"{S}.stg_orders (their orders, any buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.stg_orders` WHERE order_id IN (SELECT order_id FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h)"),
    ("silver", f"{S}.int_orders_deduplicated (buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.int_orders_deduplicated` WHERE {H.format('buyer_id')} = @h"),
    ("silver", f"{S}.stg_review (buyer_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.stg_review` WHERE {H.format('buyer_id')} = @h"),
    ("silver", f"{S}.stg_customer_shipping (c_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.stg_customer_shipping` WHERE {H.format('c_id')} = @h"),
    ("silver", f"{S}.stg_shipping_details (their address_ids)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.stg_shipping_details` WHERE address_id IN (SELECT address_id FROM `{PROJECT}.{W}.customer_shipping` WHERE {H.format('c_id')} = @h)"),
    ("silver", f"{S}.int_buyer_country (c_id)", f"SELECT COUNT(*) FROM `{PROJECT}.{S}.int_buyer_country` WHERE {H.format('c_id')} = @h"),
    ("gold", f"{G}.fct_order_items (their order_ids, no person column)", f"SELECT COUNT(*) FROM `{PROJECT}.{G}.fct_order_items` WHERE order_id IN (SELECT order_id FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h)"),
    ("gold", f"{G}.fct_order_items: their country (ZZ = unlinked)", f"SELECT STRING_AGG(DISTINCT country_code) FROM `{PROJECT}.{G}.fct_order_items` WHERE order_id IN (SELECT order_id FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h)"),
]


def trace(h):
    print(f"# Trace of buyer sha256 {h}, {datetime.datetime.now():%Y-%m-%d %H:%M}\n")
    print("layer | place | rows")
    for layer, place, sql in PLACES:
        try:
            v = q(sql.replace("COUNT(*)", "COUNT(*) AS n").replace("STRING_AGG(DISTINCT country_code)", "STRING_AGG(DISTINCT country_code) AS n"), h=h)[0].n
        except Exception as e:
            v = f"FAILED {str(e).splitlines()[0][:120]}"
        print(f"{layer} | {place} | {v}")


def bronze(h):
    """Which bronze objects hold the person: from the partition of each row."""
    print(f"# Bronze objects holding buyer sha256 {h}\n")
    for table, part, key in [("orders", "order_month", "buyer_id"), ("review", "ingest_date", "buyer_id"),
                             ("customer_shipping", "ingest_date", "c_id")]:
        for r in q(f"SELECT DISTINCT CAST({part} AS STRING) AS p FROM `{PROJECT}.{W}.{table}` WHERE {H.format(key)} = @h", h=h):
            print(f"gs://data-engineering-i2-ytno-bronze/bronze/postgres/{table}/{part}={r.p}/")
    for r in q(f"SELECT DISTINCT CAST(order_month AS STRING) AS p FROM `{PROJECT}.{W}.order_items` WHERE order_id IN (SELECT order_id FROM `{PROJECT}.{W}.orders` WHERE {H.format('buyer_id')} = @h)", h=h):
        print(f"gs://data-engineering-i2-ytno-bronze/bronze/postgres/order_items/order_month={r.p}/")
    for r in q(f"SELECT DISTINCT CAST(s.ingest_date AS STRING) AS p FROM `{PROJECT}.{W}.shipping_details` s WHERE address_id IN (SELECT address_id FROM `{PROJECT}.{W}.customer_shipping` WHERE {H.format('c_id')} = @h)", h=h):
        print(f"gs://data-engineering-i2-ytno-bronze/bronze/postgres/shipping_details/ingest_date={r.p}/")
    for r in q(f"SELECT DISTINCT CAST(event_date AS STRING) AS p FROM `{PROJECT}.{W}.ext_clickstream` WHERE {H.format('buyer_id')} = @h", h=h):
        print(f"gs://data-engineering-i2-ytno-bronze/bronze/clickstream/event_date={r.p}/")
    print("plus the legacy export, same partitions: gs://data-engineering-i2-ytno-bronze/bronze/legacy_csv/{orders,order_items,review,customer_shipping,shipping_details,customer,buyer,...}/")


if __name__ == "__main__":
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    if cmd == "pick":
        print(q(f"SELECT {H.format('@b')} AS h", b=pick())[0].h)
    elif cmd == "request":
        request(pick() if arg in (None, "pick") else arg)
    elif cmd == "trace":
        trace(arg)
    elif cmd == "bronze":
        bronze(arg)
