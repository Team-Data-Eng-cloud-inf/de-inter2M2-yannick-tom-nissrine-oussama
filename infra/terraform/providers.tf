provider "google" {
  # The shared course project. Every resource below inherits it, so a second
  # project would only need a different terraform.tfvars, not edited resources.
  project = var.project_id
  region  = var.region
}
