# Terraform itself: which version may run this, which provider, and where the
# state lives.

terraform {
  # Older Terraform cannot read `import` blocks with for_each, and fails with an
  # error that does not mention versions. The course installs 1.16.
  required_version = ">= 1.9"

  required_providers {
    google = {
      source = "hashicorp/google"
      # Allow 8.x minor upgrades, never 9.0 by surprise. The exact version that
      # ran is pinned in .terraform.lock.hcl, which is committed.
      version = "~> 8.4"
    }
  }

  # State lives in a bucket, not on a laptop (ADR-0008). The bucket was made by
  # hand, once, because Terraform cannot keep its state inside something it
  # manages (docs/infra.md). A backend block takes no variables: the name is a
  # literal on purpose.
  backend "gcs" {
    bucket = "data-engineering-i2-ytno-tfstate"
    prefix = "platform"
  }
}
