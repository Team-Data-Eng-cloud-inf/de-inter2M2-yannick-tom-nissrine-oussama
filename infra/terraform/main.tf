# The platform built by hand in lessons 2 to 7, written down. Every resource
# below already existed when this file was written: imports.tf adopts them, and
# `terraform plan` printing "No changes" is the proof that this file describes
# what is really there (docs/infra.md).

# ---------------------------------------------------------------------------
# Bronze (lesson 2, ADR-0002): the landing zone. Everything else is rebuilt
# from it (ADR-0007), so the settings here are the ones that protect it.
# ---------------------------------------------------------------------------
resource "google_storage_bucket" "bronze" {
  name          = "${var.project_id}-${var.prefix}-bronze"
  location      = upper(var.region) # the API reports EUROPE-WEST1; lower case would plan a replace
  storage_class = "STANDARD"

  # Access decided by IAM bindings only, no per-object ACLs (infra/iam.md).
  uniform_bucket_level_access = true
  # The bucket cannot be made public, even by mistake: it holds customers' names,
  # addresses and phone numbers.
  public_access_prevention = "enforced"

  # Refuse to delete the bucket while it holds objects. A typo in `name` or
  # `location` plans a replace (destroy, then create); with this false, that
  # replace fails instead of emptying bronze.
  force_destroy = false

  # team, environment and pipeline come from default_labels (providers.tf).
  # Until lesson 9 this bucket also carried lesson = "l02"; dropped because no
  # cost question is answered by it and git history already says when.
  labels = { layer = "bronze" }

  # A deleted object stays recoverable for 7 days. Also a copy that survives an
  # erasure request (lesson 10), so it is a choice, not a default we forgot.
  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  # infra/lifecycle.json, applied on 2026-11-01. Cooler classes as bronze ages;
  # no Delete rule, because bronze promises that nothing which arrived is lost.
  lifecycle_rule {
    condition {
      age            = 30
      matches_prefix = ["bronze/"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
  lifecycle_rule {
    condition {
      age            = 90
      matches_prefix = ["bronze/"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }
  lifecycle_rule {
    condition {
      age            = 365
      matches_prefix = ["bronze/"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "ARCHIVE"
    }
  }
}

# ---------------------------------------------------------------------------
# Warehouse (lessons 4-5, ADR-0004/0005). Terraform owns the datasets, not the
# tables in them: load_warehouse replaces the tables every run (ADR-0007) and
# dbt rebuilds silver and gold, so declaring tables here would make every
# pipeline run look like drift.
# ---------------------------------------------------------------------------
# Bronze working set, reloaded from the bucket by load_warehouse every day (L04).
resource "google_bigquery_dataset" "warehouse" {
  dataset_id  = "${var.prefix}_warehouse"
  description = "Bronze working set, tuned tables and the daily-demand view (lesson 4)"
  labels      = { layer = "warehouse" }
  location    = upper(var.region)

  # Lesson 10: the complete list of who holds this dataset. Declaring access
  # makes Terraform authoritative for it: projectReaders and projectWriters,
  # BigQuery's defaults, are removed (governance.tf, docs/governance.md).
  access {
    role          = "OWNER"
    special_group = "projectOwners"
  }
  access {
    role          = "OWNER"
    user_by_email = var.dataset_owner
  }
  dynamic "access" {
    for_each = local.dataset_writers
    content {
      role          = "WRITER"
      user_by_email = access.value
    }
  }
}

# dbt staging and intermediate views: one agreed version of each record (L05).
# Unlabelled from L05 to L09: nothing it stored could be attributed until then.
resource "google_bigquery_dataset" "silver" {
  dataset_id = "${var.prefix}_silver"
  location   = upper(var.region)
  labels     = { layer = "silver" }

  # Lesson 10: the complete list of who holds this dataset. Declaring access
  # makes Terraform authoritative for it: projectReaders and projectWriters,
  # BigQuery's defaults, are removed (governance.tf, docs/governance.md).
  access {
    role          = "OWNER"
    special_group = "projectOwners"
  }
  access {
    role          = "OWNER"
    user_by_email = var.dataset_owner
  }
  dynamic "access" {
    for_each = local.dataset_writers
    content {
      role          = "WRITER"
      user_by_email = access.value
    }
  }
}

# dbt marts at declared, tested grains: the only layer consumers read (L05).
# Unlabelled from L05 to L09: nothing it stored could be attributed until then.
resource "google_bigquery_dataset" "gold" {
  dataset_id = "${var.prefix}_gold"
  location   = upper(var.region)
  labels     = { layer = "gold" }

  # Lesson 10: the complete list of who holds this dataset. Declaring access
  # makes Terraform authoritative for it: projectReaders and projectWriters,
  # BigQuery's defaults, are removed (governance.tf, docs/governance.md).
  access {
    role          = "OWNER"
    special_group = "projectOwners"
  }
  access {
    role          = "OWNER"
    user_by_email = var.dataset_owner
  }
  dynamic "access" {
    for_each = local.dataset_writers
    content {
      role          = "WRITER"
      user_by_email = access.value
    }
  }
}
