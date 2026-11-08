# ADR-0008: Keep Terraform state in a versioned Cloud Storage bucket, made by hand once

- **Status:** accepted
- **Date:** 2026-11-07
- **Author:** Tom Bouillaguet
- **Lesson:** L08

## Context

Since lesson 8 the platform is declared in `infra/terraform/`
([infra](../infra.md)). Terraform keeps a state file: the map from each address
in our files to the real resource it adopted or created. Without it, the next
`plan` believes nothing exists. The facts that constrain where it lives:

| Fact | Source |
|---|---|
| Four people may run `terraform apply` on the same resources, from four laptops or from Cloud Shell | the group |
| The state lists every resource and every member address of the bucket's IAM; it can hold secrets if a resource ever outputs one (we create no keys for that reason) | `terraform show` |
| `data-engineering-i2` is shared by the whole cohort, and we cannot read its IAM policy (`get-iam-policy` denied) | infra/iam.md |
| We can create buckets and change their IAM, which means our own access to Cloud Storage comes from a project-level role, very likely the same for every student | we created both buckets |
| A backend block takes no variables: the bucket name is a literal in `versions.tf` | lesson 8 |

## Options considered

| Option | Buys us | Costs us |
|---|---|---|
| Local state | Nothing to set up | One laptop holds the only copy; nobody else can apply, and a lost laptop loses the map |
| **A `gcs` bucket (ours)** | Shared by all four of us, versioned, locked while an apply runs (the backend writes a lock object), in the same project and region as the rest | A bucket Terraform cannot manage itself, made by hand; readable by whoever has project-level storage access |
| Terraform Cloud | Locking, history, policy checks, managed | An account each; our state, with everyone's address in it, on another company's platform; outside the course's project |

## Criteria

- **Shared:** any member can plan and apply, and sees what the others applied.
- **Recoverable:** a deleted or corrupted state can be brought back.
- **No new account or secret:** works with the Google login we already have.
- **Who can read it:** no wider than the data it describes.

The bucket meets the first three. The fourth is only partly met (below).

## Decision

State lives in `gs://data-engineering-i2-ytno-tfstate`, prefix `platform`
(`versions.tf`): europe-west1, uniform access, public access prevention
enforced, **object versioning on**, labels `team=ytno, layer=terraform-state,
lesson=l08`. It was created once with `infra/scripts/create-state-bucket.sh`
on 2026-11-07, which also removed the two default `projectViewer` bindings, as
we did on bronze in L02. It is not in the Terraform configuration on purpose: a
`terraform destroy` must never be able to delete its own state.

## Consequences

**Who can read the bucket.** Its own policy names only the default
`projectOwner` and `projectEditor` legacy bindings: the teaching team, and
anyone they made Editor. But we read and write it through a project-level
role, not through a binding on the bucket, and the same role is very likely
held by every student of the cohort. We cannot verify that: reading the
project's IAM policy is denied to us. So in practice **anyone in the course
project can probably read our state**, and with it the list of our resources
and our four school addresses. That is acceptable for a course and would not be
for a company: there, the state bucket would sit in a project only the platform
team can reach.

**What happens if somebody deletes the state file.** Versioning keeps every
previous generation: after this lesson's runs there were 14. We list them with
`gcloud storage ls -a gs://data-engineering-i2-ytno-tfstate/platform/` and
copy the last good one back over `default.tfstate`. Without versioning,
Terraform would forget everything: the next `plan` would propose to create the
bucket and the datasets again, and the `apply` would fail on names that already
exist. The way back would be to adopt everything again, which is exactly what
`imports.tf` records, so we keep it after the first apply.

**Easier:** any member can run `plan` and see the same thing; two applies at
once are refused by the lock instead of corrupting the state.

**Harder:** one more bucket made by hand, recorded in [infra](../infra.md); a
stale lock after a crashed apply must be released with `terraform force-unlock`.

**What would change our mind:** a project of our own, where the state bucket
could be restricted to the four of us; or a second environment, which would
get its own prefix rather than its own bucket.
