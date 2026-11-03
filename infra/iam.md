# Access to the bronze bucket

Every IAM binding on `gs://data-engineering-i2-ytno-bronze`, as applied.

**Checked on 2026-11-03** with:

```bash
gcloud storage buckets get-iam-policy gs://data-engineering-i2-ytno-bronze
gcloud storage buckets describe gs://data-engineering-i2-ytno-bronze
```

The first gives the bindings below, the second the bucket settings and the
lifecycle rules, which match [`lifecycle.json`](lifecycle.json).

Re-run it after any change, and update this table in the same pull request. A
table that no longer matches the bucket is worse than no table.

## Bindings

| Principal | Role | Scope | Why |
|---|---|---|---|
| `projectOwner:data-engineering-i2` | `roles/storage.legacyBucketOwner` | bucket | Default binding, kept: the teaching team administers the project and reads our work through it |
| `projectEditor:data-engineering-i2` | `roles/storage.legacyBucketOwner` | bucket | Default binding, kept: we cannot see who holds Editor on the shared project (see gaps below), so removing it could lock out the teacher |
| `projectOwner:data-engineering-i2` | `roles/storage.legacyObjectOwner` | all objects | Default binding, kept: the only principals allowed to delete or overwrite objects, which erasure requests will need (lesson 10) |
| `projectEditor:data-engineering-i2` | `roles/storage.legacyObjectOwner` | all objects | Default binding, kept, same reason as above |
| `user:ymartini@albertschool.com`, `user:tbouillaguet@albertschool.com`, `user:nifegh@albertschool.com`, `user:ooubenal@albertschool.com` | `roles/storage.objectViewer` | all objects | Group members read bronze to check loads and build silver |
| same four users | `roles/storage.objectCreator` | all objects | Group members land files in bronze. This role can create objects but **cannot overwrite or delete** them, which enforces the bronze promise: what arrived stays unchanged |

## Removed

| Principal | Role | Why it was removed |
|---|---|---|
| `projectViewer:data-engineering-i2` | `roles/storage.legacyBucketReader` | `data-engineering-i2` is shared by the whole cohort: this default binding let anyone with Viewer on the project list our bucket |
| `projectViewer:data-engineering-i2` | `roles/storage.legacyObjectReader` | Same, but for reading the objects, which will hold customers' names, addresses and phone numbers |

## Bucket settings that also control access

| Setting | Value | Effect |
|---|---|---|
| Uniform bucket-level access | on | Access is decided by the bindings above only; no per-object ACLs |
| Public access prevention | enforced | The bucket cannot be made public, even by mistake |
| Soft delete | 7 days | A deleted object stays recoverable for a week: a copy that survives an erasure (lesson 10) |

## Known gaps

- **We cannot read the project's IAM policy.** `gcloud projects get-iam-policy`
  is denied to us, so we do not know who holds Owner or Editor on
  `data-engineering-i2`. If other students are Editors, they keep full access
  to this bucket through the two `legacy*Owner` bindings, and we cannot verify
  or change that from here.
- **No service account yet.** `iam.serviceAccounts.list` is denied to us, so
  the pipelines of lesson 3 have no identity of their own. Until one exists,
  files are landed by group members with their personal accounts.
- **Group members cannot delete.** Fixing a wrong upload, or erasing a
  customer, needs a project Owner or Editor. This is deliberate for bronze; we
  revisit it in lesson 10.

## Change log

| Date | Change | By |
|---|---|---|
| 2026-11-01 | Bucket created; group members granted `objectViewer` + `objectCreator`; `projectViewer` bindings removed | Yannick Martini |
| 2026-11-03 | Re-checked, no change: bindings, uniform access, public access prevention, 7-day soft delete and the three lifecycle rules all match the bucket | Oussama Oubenal |