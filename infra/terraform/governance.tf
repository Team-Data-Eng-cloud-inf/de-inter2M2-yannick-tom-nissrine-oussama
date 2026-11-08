# Lesson 10: what the data is, and who may read it (docs/governance.md,
# ADR-0010).
#
# A taxonomy is a named set of classes; a policy tag is one class. Tags are
# named for what the data IS, never for who may see it: the audience changes,
# the data does not. Columns are tagged by governance/apply_policy_tags.py,
# because Terraform does not manage the tables (load_warehouse replaces them
# every run, docs/infra.md).
#
# Nobody is granted roles/datacatalog.categoryFineGrainedReader: no job of the
# platform reads these columns (checked before tagging, docs/governance.md), so
# the only reader would be a person, through the request route of the access
# matrix. Data Catalog resources take no labels: the lesson 9 convention cannot
# reach them, which docs/costs.md records.

resource "google_data_catalog_taxonomy" "classes" {
  display_name = "${var.prefix}-data-classes"
  description  = "Albert's Marketplace, group ${var.prefix}: personal-data classes enforced on BigQuery columns (docs/governance.md)"
  region       = var.region

  # Not optional. Without it the taxonomy is created and enforces nothing
  # (lesson 10 demo, section 3).
  activated_policy_types = ["FINE_GRAINED_ACCESS_CONTROL"]
}

# Identifies a person on its own: reach them, or find their door.
resource "google_data_catalog_policy_tag" "pii_contact" {
  taxonomy     = google_data_catalog_taxonomy.classes.id
  display_name = "pii-contact"
  description  = "Directly identifying contact data: phone number, street address. Identifies a person on its own."
}

# Does not identify alone, does in combination (a postcode and a town narrow a
# household down to a few doors).
resource "google_data_catalog_policy_tag" "pii_location" {
  taxonomy     = google_data_catalog_taxonomy.classes.id
  display_name = "pii-location"
  description  = "Indirect location data finer than a country: postcode, town, region. Identifying in combination."
}

# ---------------------------------------------------------------------------
# Who holds each dataset (used by main.tf). Until lesson 10 BigQuery's defaults
# stood: projectReaders could read, and projectWriters write, all three
# datasets, i.e. every student of the cohort with a role on the shared project,
# phone numbers and addresses included. Now: the teaching team (projectOwners),
# the member who created the datasets, and the other members as writers.
# ---------------------------------------------------------------------------
locals {
  dataset_writers = setsubtract(toset(var.members), [var.dataset_owner])
}
