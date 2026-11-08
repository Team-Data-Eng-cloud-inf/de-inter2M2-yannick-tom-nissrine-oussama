provider "google" {
  # The shared course project. Every resource below inherits it, so a second
  # project would only need a different terraform.tfvars, not edited resources.
  project = var.project_id
  region  = var.region

  # Our label convention (lesson 9, docs/costs.md and ADR-0009). Three keys are
  # the same on everything, so they are set once here and every resource that
  # takes labels gets them, including resources added later: nobody has to
  # remember. The fourth key, `layer`, differs per resource and is set on it.
  # Labels are metadata: changing them never replaces a resource.
  #   team        who to ask about the cost
  #   environment so course work is never read as production
  #   pipeline    which workload: the one Airflow DAG of lesson 7
  default_labels = {
    team        = var.prefix
    environment = "lab"
    pipeline    = "ytno-daily"
  }
}
