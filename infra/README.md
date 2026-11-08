# Infrastructure

The platform's cloud resources, declared as code since **L08** (`terraform/`).
Before L08 they were made by hand; [`iam.md`](iam.md) and
[`lifecycle.json`](lifecycle.json) record what was applied then, and the
Terraform now says the same thing.

- **What is declared, why, and what is not:** [`docs/infra.md`](../docs/infra.md)
- **Where the state lives, and why:** [ADR-0008](../docs/adr/0008-remote-state.md)
- **From L08, changes go through code, not the console.** A change made in the
  console shows up in the next `terraform plan` as a drift.
- L09 adds labels and budgets; L10 tightens access.

## Run it

Needs Terraform ≥ 1.9 (the course installs 1.16.4) and your school login
(`gcloud auth application-default login`). From the repository root:

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # git-ignored
terraform init                                 # connects to the state bucket
terraform plan                                 # expect: No changes.
```

Google Cloud Shell has the same login and works too. The state bucket was
created once with [`scripts/create-state-bucket.sh`](scripts/create-state-bucket.sh).
