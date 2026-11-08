"""Give every group member BigQuery Data Editor on the group's datasets.

Why: the DAG runs dbt and the warehouse load with the credentials of whoever
runs it. Datasets created by one member are not writable by the others, so a
teammate's run fails on access (request of 2026-11-05).

Data Editor reads, creates and replaces tables and views in a dataset; it
cannot delete the dataset or change who has access. Recorded in infra/iam.md.

Run by a dataset owner (whoever created the datasets):
  python scripts/grant_dataset_access.py
Safe to re-run: a member who already has the role is left as is.
"""

from google.cloud import bigquery

PROJECT = "data-engineering-i2"
DATASETS = ["ytno_warehouse", "ytno_silver", "ytno_gold"]
MEMBERS = ["tbouillaguet@albertschool.com", "nifegh@albertschool.com",
           "ooubenal@albertschool.com"]
ROLE = "roles/bigquery.dataEditor"

client = bigquery.Client(project=PROJECT, location="europe-west1")
for name in DATASETS:
    dataset = client.get_dataset(f"{PROJECT}.{name}")
    entries = list(dataset.access_entries)
    have = {(e.role, e.entity_id) for e in entries}
    added = []
    for member in MEMBERS:
        if (ROLE, member) not in have:
            entries.append(bigquery.AccessEntry(role=ROLE, entity_type="userByEmail",
                                                entity_id=member))
            added.append(member)
    if added:
        dataset.access_entries = entries
        client.update_dataset(dataset, ["access_entries"])
    print(f"{name:15} added: {', '.join(added) or 'nothing (already granted)'}")
    for e in client.get_dataset(f"{PROJECT}.{name}").access_entries:
        if e.entity_type == "userByEmail":
            print(f"    {e.role:30} {e.entity_id}")
