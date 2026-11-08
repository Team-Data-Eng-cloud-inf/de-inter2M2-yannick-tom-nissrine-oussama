# Who can do what, at the level of one resource. Project-level bindings are
# out of reach: the course project does not grant the role that sets them
# (lesson 8, "what is in scope for access"), and lesson 10 is about why.
#
# These are *_iam_member resources: each adds one member to one role and leaves
# every other member alone. That is why the two default legacy bindings
# (projectOwner/projectEditor -> legacyBucketOwner and legacyObjectOwner) are
# not declared and are not touched: the teaching team reads our work through
# them (infra/iam.md).

# ---------------------------------------------------------------------------
# Group members on bronze (lesson 2, infra/iam.md): read, and create but never
# overwrite or delete, which is what keeps the bronze promise.
# ---------------------------------------------------------------------------
resource "google_storage_bucket_iam_member" "members_read_bronze" {
  for_each = toset(var.members)

  bucket = google_storage_bucket.bronze.name
  role   = "roles/storage.objectViewer"
  member = "user:${each.value}"
}

resource "google_storage_bucket_iam_member" "members_land_bronze" {
  for_each = toset(var.members)

  bucket = google_storage_bucket.bronze.name
  role   = "roles/storage.objectCreator"
  member = "user:${each.value}"
}

# ---------------------------------------------------------------------------
# NOT DECLARED: the ML team's service account (lesson 2) and its read access to
# gold. It never existed: `iam.serviceAccounts.create` is refused on this
# project (Error 403, IAM_PERMISSION_DENIED, terraform apply on 2026-11-07),
# as `iam.serviceAccounts.list` already was in lesson 2 (infra/iam.md).
# docs/infra.md records the gap. Uncomment these two resources once the
# teaching team grants the role; nothing else needs to change.
# ---------------------------------------------------------------------------
# resource "google_service_account" "ml_reader" {
#   account_id   = "${var.prefix}-ml-reader"
#   display_name = "ML team reader (${var.prefix}): reads gold only"
# }
#
# resource "google_bigquery_dataset_iam_member" "ml_reads_gold" {
#   dataset_id = google_bigquery_dataset.gold.dataset_id
#   role       = "roles/bigquery.dataViewer"
#   member     = "serviceAccount:${google_service_account.ml_reader.email}"
# }
