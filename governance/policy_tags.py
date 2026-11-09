"""Lesson 10: tag classified columns, and prove the tag is enforced.

  python governance/policy_tags.py show      # read-only: tags on each column
  python governance/policy_tags.py apply     # tag the columns listed in CLASSIFIED,
                                            # and write governance/schemas/<table>.json
  python governance/policy_tags.py verify    # try to read them: must be refused
  python governance/policy_tags.py reload    # reload shipping_details exactly as
                                            # load_warehouse does, then show tags
  python governance/policy_tags.py remove    # undo: strip the tags (rollback)
  python governance/policy_tags.py reapply   # put governance/schemas/*.json back (as the DAG does)
  python governance/policy_tags.py diagnose  # what Data Catalog says we hold on each tag

The tag resource names come from Terraform (`terraform output policy_tags`),
which created the taxonomy (infra/terraform/governance.tf). Tagging edits the
table's schema: it takes effect at once, for every reader, owners included.
"""

import json
import subprocess
import sys
from pathlib import Path

from google.cloud import bigquery

PROJECT = "data-engineering-i2"
DATASET = "ytno_warehouse"
BUCKET = "data-engineering-i2-ytno-bronze"
CAP = 1024**3
SCHEMAS = Path(__file__).parent / "schemas"  # tagged schemas, re-applied by the DAG

# docs/governance.md, section 1. Only the warehouse holds these columns:
# silver and gold never select them (stg_shipping_details drops them).
CLASSIFIED = {
    "shipping_details": {
        "street_address": "pii-contact",
        "phone": "pii-contact",
        "zip": "pii-location",
        "city": "pii-location",
        "state": "pii-location",
    },
}

bq = bigquery.Client(project=PROJECT)
PII_COLUMNS = {c for cols in CLASSIFIED.values() for c in cols}  # never printed


def tag_names():
    out = subprocess.run(["terraform", "-chdir=infra/terraform", "output", "-json", "policy_tags"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def show():
    for table in CLASSIFIED:
        t = bq.get_table(f"{PROJECT}.{DATASET}.{table}")
        for f in t.schema:
            tags = list(f.policy_tags.names) if f.policy_tags else []
            print(f"{DATASET}.{table}.{f.name} | {f.field_type} | {tags or '-'}")


def set_tags(names):
    for table, cols in CLASSIFIED.items():
        t = bq.get_table(f"{PROJECT}.{DATASET}.{table}")
        schema = []
        for f in t.schema:
            api = f.to_api_repr()
            if names is None and f.name in cols:
                api["policyTags"] = {"names": []}  # an empty list removes the tag
            elif names is not None and f.name in cols:
                api["policyTags"] = {"names": [names[cols[f.name]]]}
            schema.append(bigquery.SchemaField.from_api_repr(api))
        t.schema = schema
        bq.update_table(t, ["schema"])
        print(f"updated {DATASET}.{table}")
        if names is not None:
            # load_warehouse replaces the table every run, and a load replaces
            # the schema with the Parquet file's, which carries no tag
            # (`reload`, 2026-11-08). The DAG re-applies this file after the
            # load (orchestration/dags/ytno_daily.py).
            path = SCHEMAS / f"{table}.json"
            path.write_text(json.dumps([f.to_api_repr() for f in schema], indent=2) + "\n")
            print(f"wrote {path}")
    show()


def run(label, sql):
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=CAP, use_query_cache=False,
                                  labels={"team": "ytno", "pipeline": "governance", "environment": "lab"})
    print(f"\n-- {label}\n{sql}")
    try:
        rows = list(bq.query(sql, job_config=cfg).result())
        first = {k: ("<redacted>" if k in PII_COLUMNS else v) for k, v in dict(rows[0]).items()} if rows else None
        print(f"OK: {len(rows)} rows; first: {first}")
    except Exception as e:
        print(f"REFUSED: {e}")


def verify():
    t = f"`{PROJECT}.{DATASET}.shipping_details`"
    run("1. the lecture's query: must be refused", f"SELECT street_address, city, zip, phone FROM {t} LIMIT 5")
    run("2. one tagged column, named: must be refused", f"SELECT address_id, phone FROM {t} LIMIT 5")
    run("3. everything else: must work", f"SELECT * EXCEPT (street_address, phone, zip, city, state) FROM {t} LIMIT 5")
    run("4. what the pipeline reads (stg_shipping_details): must work",
        f"SELECT COUNT(*) AS n FROM `{PROJECT}.ytno_silver.stg_shipping_details`")


def reload():
    """load_warehouse, for this one table: bq load --replace, Parquet, hive partitions."""
    prefix = f"gs://{BUCKET}/bronze/postgres/shipping_details"
    cfg = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        labels={"team": "ytno", "pipeline": "governance", "environment": "lab"},
    )
    hp = bigquery.HivePartitioningOptions()
    hp.mode = "AUTO"
    hp.source_uri_prefix = prefix + "/"
    cfg.hive_partitioning = hp
    job = bq.load_table_from_uri(prefix + "/*", f"{PROJECT}.{DATASET}.shipping_details", job_config=cfg)
    job.result()
    print(f"reloaded: {bq.get_table(f'{PROJECT}.{DATASET}.shipping_details').num_rows} rows")
    show()


def reapply():
    """What load_warehouse now does after its loads: put the saved schema back."""
    for path in sorted(SCHEMAS.glob("*.json")):
        t = bq.get_table(f"{PROJECT}.{DATASET}.{path.stem}")
        t.schema = [bigquery.SchemaField.from_api_repr(f) for f in json.loads(path.read_text())]
        bq.update_table(t, ["schema"])
        print(f"re-applied {path.name}")
    show()


def diagnose():
    """Why is a tagged column still readable? Ask Data Catalog what we hold."""
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    s = AuthorizedSession(creds)
    h = {"x-goog-user-project": PROJECT}
    base = "https://datacatalog.googleapis.com/v1/"
    for label, name in tag_names().items():
        tax = name.split("/policyTags/")[0]
        print(f"\n## {label}: {name}")
        print("taxonomy:", s.get(base + tax, headers=h).json())
        print("taxonomy IAM policy:", s.post(base + tax + ":getIamPolicy", json={}, headers=h).json())
        print("we hold on the taxonomy:", s.post(base + tax + ":testIamPermissions", json={"permissions": [
            "datacatalog.categories.fineGrainedGet", "datacatalog.taxonomies.get",
            "datacatalog.taxonomies.delete"]}, headers=h).json())
        perms = ["datacatalog.categories.fineGrainedGet", "datacatalog.categories.getIamPolicy",
                 "datacatalog.categories.setIamPolicy"]
        print("we hold on the tag:", s.post(base + name + ":testIamPermissions",
                                            json={"permissions": perms}, headers=h).json())
        print("tag IAM policy:", s.post(base + name + ":getIamPolicy", json={}, headers=h).json())
    # Project level cannot be asked: the Cloud Resource Manager API is not
    # enabled on the shared project (403 SERVICE_DISABLED, 2026-11-08), and
    # getIamPolicy is refused anyway (governance/results/project-iam-*.txt).


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "show"
    {"show": show, "apply": lambda: set_tags(tag_names()), "remove": lambda: set_tags(None),
     "verify": verify, "reload": reload, "reapply": reapply, "diagnose": diagnose}[action]()
