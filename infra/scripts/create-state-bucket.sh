#!/usr/bin/env bash
# The one resource made by hand in lesson 8, on purpose: the bucket that holds
# Terraform's state cannot be managed by the configuration whose state it holds
# (a `terraform destroy` would delete its own state). Run once; re-running is safe.
set -euo pipefail

PROJECT="${PROJECT:-data-engineering-i2}"
BUCKET="gs://${PROJECT}-ytno-tfstate"

if ! gcloud storage buckets describe "$BUCKET" >/dev/null 2>&1; then
  gcloud storage buckets create "$BUCKET" --project="$PROJECT" \
    --location=europe-west1 --uniform-bucket-level-access --public-access-prevention
fi

# Labels: the convention of docs/costs.md, by hand because Terraform does not
# manage this bucket (pipeline=terraform: it serves Terraform, not the DAG).
# Versioning: every apply writes a new generation of the state file, so a
# deleted or corrupted state can be restored from the previous one (ADR-0008).
gcloud storage buckets update "$BUCKET" --versioning \
  --update-labels=team=ytno,environment=lab,pipeline=terraform,layer=terraform-state \
  --remove-labels=lesson

# Same as bronze (infra/iam.md): the project is shared by the cohort, and the
# default projectViewer bindings would let any student read our state, which
# lists every resource and member address.
gcloud storage buckets remove-iam-policy-binding "$BUCKET" \
  --member="projectViewer:${PROJECT}" --role=roles/storage.legacyBucketReader 2>/dev/null || true
gcloud storage buckets remove-iam-policy-binding "$BUCKET" \
  --member="projectViewer:${PROJECT}" --role=roles/storage.legacyObjectReader 2>/dev/null || true

gcloud storage buckets describe "$BUCKET" --format="yaml(name,location,versioning_enabled,public_access_prevention,uniform_bucket_level_access,labels)"
gcloud storage buckets get-iam-policy "$BUCKET" --format="table(bindings.role,bindings.members)"
