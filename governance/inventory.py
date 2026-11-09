"""Lesson 10: every column we keep in BigQuery, and what protects it today.

Read-only: lists datasets, tables, schemas, policy tags, dataset access
entries and Data Catalog taxonomies. Nothing is created or changed.

  python governance/inventory.py > governance/results/inventory-$(date +%F).txt
"""

import google.auth
from google.auth.transport.requests import AuthorizedSession
from google.cloud import bigquery

PROJECT, LOCATION, PREFIX = "data-engineering-i2", "europe-west1", "ytno_"
bq = bigquery.Client(project=PROJECT)

print("## 1. Columns, per table (dataset | table | type | column | data type | policy tags)\n")
for ds in sorted(d.dataset_id for d in bq.list_datasets() if d.dataset_id.startswith(PREFIX)):
    for t in sorted(bq.list_tables(f"{PROJECT}.{ds}"), key=lambda t: t.table_id):
        table = bq.get_table(t.reference)
        for f in table.schema:
            tags = ",".join(f.policy_tags.names) if f.policy_tags else ""
            print(f"{ds} | {t.table_id} | {table.table_type} | {f.name} | {f.field_type} | {tags}")

print("\n## 2. Who has access to each dataset (dataset access entries)\n")
for ds in sorted(d.dataset_id for d in bq.list_datasets() if d.dataset_id.startswith(PREFIX)):
    for e in bq.get_dataset(f"{PROJECT}.{ds}").access_entries:
        print(f"{ds} | {e.role} | {e.entity_type} | {e.entity_id}")

print("\n## 3. Data Catalog taxonomies in the project\n")
creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
s = AuthorizedSession(creds)
r = s.get(f"https://datacatalog.googleapis.com/v1/projects/{PROJECT}/locations/{LOCATION}/taxonomies",
          headers={"x-goog-user-project": PROJECT})
if r.status_code != 200:
    print(f"HTTP {r.status_code}: {r.text[:400]}")
else:
    for tx in r.json().get("taxonomies", []):
        print(f"{tx['name']} | {tx.get('displayName')} | {tx.get('activatedPolicyTypes')}")
    if not r.json().get("taxonomies"):
        print("(none)")
