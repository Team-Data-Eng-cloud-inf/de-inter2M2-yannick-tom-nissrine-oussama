# Infrastructure as code

Lesson 8 asks: if the project disappeared today, could we rebuild the platform
in a new one? Since this lesson the answer is a directory,
[`infra/terraform/`](../infra/terraform), not a list of clicks. This page says
what is in it, why each resource exists, what could not be declared, and the
evidence that the files describe what is really there.

Everything below was run on 2026-11-07 from Google Cloud Shell, signed in as
`tbouillaguet@albertschool.com`, on project `data-engineering-i2`, with
Terraform v1.16.4 and the `hashicorp/google` provider 8.10.0 (pinned in
[`.terraform.lock.hcl`](../infra/terraform/.terraform.lock.hcl)).

## 1. Adopted, not recreated

Every resource from lessons 2 to 5 already existed. [`imports.tf`](../infra/terraform/imports.tf)
adopts them: an import block changes nothing in the cloud, it only tells the
state which real resource each address is.

| Run | Result |
|---|---|
| First `terraform plan` | `Plan: 12 to import, 2 to add, 2 to change, 0 to destroy.` |
| First `terraform apply` | 12 imports complete. The 2 "changes" were the labels of the bronze bucket and of `ytno_warehouse`: an import does not read labels into the state, so Terraform wrote the same four values back (`environment=lab`, `layer=…`, `lesson=…`, `team=ytno`); nothing changed in the cloud. The 2 additions (the ML service account and its access to gold) failed: see section 4 |
| `terraform plan` after removing the service account | `No changes. Your infrastructure matches the configuration.` |

Writing the configuration also found something nobody had written down: the
bronze bucket and `ytno_warehouse` carry four labels each, set when they were
made in lessons 2 and 4. They are now in [`main.tf`](../infra/terraform/main.tf);
without them, the first apply would have deleted them.

## 2. Why each resource exists

| Resource | Why it exists | Made by hand? |
|---|---|---|
| `google_storage_bucket.bronze` (`data-engineering-i2-ytno-bronze`) | The landing zone from lesson 2. Everything after it is rebuilt from it (ADR-0007), so its settings are the ones that protect the data: uniform access, public access blocked, 7-day soft delete, lifecycle to colder classes with no delete rule, `force_destroy = false` | Yes in L02, **adopted** in L08 |
| `google_storage_bucket_iam_member.members_read_bronze` (×4) | Each group member reads bronze to check loads and build silver ([iam.md](../infra/iam.md)) | Yes in L02, adopted |
| `google_storage_bucket_iam_member.members_land_bronze` (×4) | Each group member lands files in bronze; `objectCreator` can create but not overwrite or delete, which keeps the bronze promise | Yes in L02, adopted |
| `google_bigquery_dataset.warehouse` (`ytno_warehouse`) | Bronze's working set as native tables, reloaded every day by `load_warehouse` (L04, L07) | Yes in L04, adopted |
| `google_bigquery_dataset.silver` (`ytno_silver`) | dbt staging and intermediate views (L05) | Created by dbt in L05, adopted |
| `google_bigquery_dataset.gold` (`ytno_gold`) | dbt marts, the only layer consumers read (L05) | Created by dbt in L05, adopted |
| State bucket `data-engineering-i2-ytno-tfstate` | Holds Terraform's state. It cannot be managed by the configuration whose state it holds: a `destroy` would delete its own state ([ADR-0008](adr/0008-remote-state.md)) | **Yes, once**, with [`create-state-bucket.sh`](../infra/scripts/create-state-bucket.sh) on 2026-11-07 |

## 3. What is deliberately not declared

| Thing | Why not |
|---|---|
| The tables inside the datasets | `load_warehouse` replaces them every day (`bq load --replace`) and dbt rebuilds silver and gold. Declared here, every pipeline run would look like drift. Terraform owns the containers; the pipeline owns the contents |
| The two default legacy bindings on bronze (`projectOwner`/`projectEditor` → `legacyBucketOwner`, `legacyObjectOwner`) | Kept on purpose in L02: the teaching team reads our work through them. `*_iam_member` resources only manage the members they name, so these stay untouched |
| The **removal** of the `projectViewer` bindings (L02) | An `*_iam_member` resource can add a member, not prove another is absent. Expressing "nobody else" needs `google_storage_bucket_iam_policy`, which is authoritative: one mistake in it removes the teacher's access. Gap: if someone re-adds `projectViewer`, `plan` will not see it. We check it by hand with `gcloud storage buckets get-iam-policy` (iam.md) |
| The Artifact Registry repository `dataeng` | It belongs to the teaching team (ADR-0006); we only push into it |
| Project-level IAM, APIs, budget | Not ours: the course project does not grant the role (lesson 8), and the lab that created the project is the teaching team's Terraform |
| Members' practice buckets (`data-engineering-i2-<name>`) | Exercise leftovers, not part of the platform; to be deleted at the end of the course |

## 4. A gap we could not close: the service account

Lesson 2 asked for a service account for the ML team. Ours never existed:
`iam.serviceAccounts.list` was refused in L02, and on 2026-11-07 the first
`terraform apply` tried to create `ytno-ml-reader` (read access to `ytno_gold`
only) and got:

```
Error: Error creating service account: googleapi: Error 403: Permission
'iam.serviceAccounts.create' denied on resource
'//cloudresourcemanager.googleapis.com/projects/data-engineering-i2'
(or it may not exist). [...] reason: IAM_PERMISSION_DENIED
```

The two resources are kept, commented out, at the end of
[`iam.tf`](../infra/terraform/iam.tf): once the teaching team grants
`roles/iam.serviceAccountAdmin`, uncommenting them and applying is the whole
fix. Until then, the pipeline runs with members' personal credentials, which
lesson 10 will have to address.

## 5. A drift we caused and caught

### First attempt: a label Terraform does not see

```bash
gcloud storage buckets update gs://data-engineering-i2-ytno-bronze --update-labels=owner=tom
terraform plan
```

```
No changes. Your infrastructure matches the configuration.
```

The label was on the bucket (`environment=lab;layer=bronze;lesson=l02;owner=tom;team=ytno`)
and Terraform did not report it. Since version 5 of the Google provider,
`labels` only manages the keys written in the configuration; a label added by
hand under a new key lives in `effective_labels` and is never flagged. **A
clean plan does not mean nobody touched the resource**; it means nobody touched
what the file declares. We removed the test label by hand
(`--remove-labels=owner`).

### Second attempt: a setting Terraform manages

Someone shortens or lengthens how long deleted files stay recoverable, in the
console, to "try something":

```bash
gcloud storage buckets update gs://data-engineering-i2-ytno-bronze --soft-delete-duration=14d
terraform plan
```

```
Terraform will perform the following actions:

  # google_storage_bucket.bronze will be updated in-place
  ~ resource "google_storage_bucket" "bronze" {
        id                          = "data-engineering-i2-ytno-bronze"
        name                        = "data-engineering-i2-ytno-bronze"
        # (18 unchanged attributes hidden)

      ~ soft_delete_policy {
          ~ retention_duration_seconds = 1209600 -> 604800
            # (1 unchanged attribute hidden)
        }

        # (4 unchanged blocks hidden)
    }

Plan: 0 to add, 1 to change, 0 to destroy.
```

Terraform never says "drift": it proposes to update the bucket in place, back
to the configuration, because the file is what it treats as true.

**Decision: overwrite.** We ran `terraform apply`; the next `plan` printed
`No changes. Your infrastructure matches the configuration.` and the bucket is
back to `retentionDurationSeconds=604800`. Overwriting was right because the
change was our own test and nobody needed it, and because 7 days is a decision
already written down: it is costed in [costs.md](costs.md) (soft-deleted
objects are billed for that long) and counted as a copy that survives an
erasure in [iam.md](../infra/iam.md). A longer window would have changed both
silently.

**Had it been an emergency fix during an incident** (say, a colleague lengthened
the window at 3am because a bad load had just deleted files they needed to
restore), we would **adopt** it: write 14 days into `main.tf`, apply, and
explain it in the pull request. Overwriting a fix without reading it would undo
the incident response, and the next `apply` by anyone would do so silently.
The rule we keep: read the plan before applying, and ask who made a change
before reverting it.

## 6. State, pins and CI

| Check | Result |
|---|---|
| State in a versioned bucket | `gs://data-engineering-i2-ytno-tfstate/platform/default.tfstate`, 14 generations after this lesson's runs; versioning on, public access blocked ([ADR-0008](adr/0008-remote-state.md)) |
| No state in git | `.gitignore` has `*.tfstate`, `*.tfstate.*` and `.terraform/` (since the template); after the push, `git log -- infra/terraform/terraform.tfstate` must print nothing |
| Provider pinned | `version = "~> 8.4"` in `versions.tf`; 8.10.0 recorded in `.terraform.lock.hcl`, committed |
| Terraform pinned | `required_version = ">= 1.9"`; CI and Cloud Shell use 1.16.4 |
| CI | [`.github/workflows/terraform.yml`](../.github/workflows/terraform.yml): `fmt -check -recursive`, `init -backend=false`, `validate` on every pull request touching `infra/`. No credentials needed |
