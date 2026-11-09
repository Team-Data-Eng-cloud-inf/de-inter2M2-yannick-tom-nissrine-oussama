variable "project_id" {
  description = "Google Cloud project everything lands in. The course gives one project to the whole cohort."
  type        = string
  # No default on purpose: a default project id silently builds in the wrong
  # place when somebody forgets to set it.
}

variable "region" {
  description = "Region for every resource: europe-west1, where bronze already lives (ADR-0002) and where the data stays under GDPR."
  type        = string
  default     = "europe-west1"
}

variable "prefix" {
  description = "Group prefix on every name, because ~20 groups share one project (ytno = Yannick, Tom, Nissrine, Oussama)."
  type        = string
  default     = "ytno"
}

variable "members" {
  description = "School accounts of the group. They read bronze and land files in it (infra/iam.md); nothing else in this file grants a person anything."
  type        = list(string)
}

variable "dataset_owner" {
  description = "The member who created the BigQuery datasets in lessons 4-5 and keeps OWNER on them (infra/iam.md). The other members are WRITER."
  type        = string
  default     = "ymartini@albertschool.com"
}
