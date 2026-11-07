# Adopt what lessons 2 to 5 built by hand. An import block changes nothing in
# the cloud: it only teaches the state which real resource each address is.
# Kept after the first apply, as the record of how the adoption happened.
# (The ML reader service account is not here: it did not exist, so it is created.)

import {
  to = google_storage_bucket.bronze
  id = "${var.project_id}-${var.prefix}-bronze"
}

import {
  to = google_bigquery_dataset.warehouse
  id = "projects/${var.project_id}/datasets/${var.prefix}_warehouse"
}

import {
  to = google_bigquery_dataset.silver
  id = "projects/${var.project_id}/datasets/${var.prefix}_silver"
}

import {
  to = google_bigquery_dataset.gold
  id = "projects/${var.project_id}/datasets/${var.prefix}_gold"
}

# Bucket IAM member ids are "b/<bucket> <role> <member>".
import {
  for_each = toset(var.members)
  to       = google_storage_bucket_iam_member.members_read_bronze[each.value]
  id       = "b/${var.project_id}-${var.prefix}-bronze roles/storage.objectViewer user:${each.value}"
}

import {
  for_each = toset(var.members)
  to       = google_storage_bucket_iam_member.members_land_bronze[each.value]
  id       = "b/${var.project_id}-${var.prefix}-bronze roles/storage.objectCreator user:${each.value}"
}
