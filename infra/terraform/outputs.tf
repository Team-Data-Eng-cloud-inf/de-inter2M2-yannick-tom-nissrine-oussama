output "bronze_bucket" {
  value = google_storage_bucket.bronze.url
}

# Read by governance/apply_policy_tags.py to tag the columns.
output "policy_tags" {
  value = {
    pii-contact  = google_data_catalog_policy_tag.pii_contact.name
    pii-location = google_data_catalog_policy_tag.pii_location.name
  }
}
