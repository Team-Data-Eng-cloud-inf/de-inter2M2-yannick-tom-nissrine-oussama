# Reproduction from a clean environment

Lesson 6: proof that a job image reproduces what it produced, recorded on
**2026-11-02** with `scripts/reproduce.sh`.

**The job:** `ingestion/legacy_to_bronze.py` from the image
`ytno-ingestion:2026-11-02-d5b428a`, converting the company's legacy CSV export
to bronze Parquet into a local folder. **Input pinned:** the same CSV files
(`legacy_csv/`, dataset v1.0.0) and the same `--ingest-date 2026-11-01`, so
the output cannot move with live traffic.

## The digests, side by side

| | Digest of `ytno-ingestion:2026-11-02-d5b428a` |
|---|---|
| At push (`docker push`, from `scripts/release_images.sh`) | `sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad` |
| Deleted from the machine (`docker rmi`) | `Deleted: sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad` |
| At pull (`docker pull` by tag) | `sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad` |

## The outputs, side by side

| | Run 1 (before deleting) | Run 2 (after pulling back) |
|---|---|---|
| Tables / objects | 27 / 135 | 27 / 135 |
| Parquet bytes | 107,650,137 | 107,650,137 |
| `manifest.json` | | `diff`: identical |
| SHA-256 over all 135 Parquet files | `6f81622f…571c008` | `6f81622f…571c008` |

**Result: `OUTPUT IDENTICAL`**, byte for byte.

## What the reproduction also showed

- **The same code outside the image produced different bytes.** Run on the
  laptop on 2026-11-01, the same script, same input, wrote **107,656,933**
  bytes; inside the image, **107,650,137**: 6,796 bytes apart, about 50 per
  file. The laptop has pandas 3.0.6; the image has the pinned 3.0.5, and pandas
  writes its version into every Parquet file's metadata. The data is the same,
  the files are not. Pinning is what makes "the same output" mean bytes.
- **Step 1 failed**: reading the push digest back with `gcloud` broke under
  Git Bash's path setting (`MSYS_NO_PATHCONV`), see below. The push digest is
  in the release log instead (first row of the table). The script is fixed
  for next time; the transcript is left as it ran.
- **Not every layer was downloaded again.** `docker rmi` removed the image,
  but layers it shares with `ytno-dbt` (the same Python base) stayed on the
  machine, so the pull printed `Already exists` for them. The digest check is
  what proves the pulled image is the pushed one, whichever layers came from
  where.

## Release log (digests at push)

```
2026-11-02-d5b428a: digest: sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad size: 856
== pushed europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
2026-11-02-d5b428a: digest: sha256:f3fa13aaf9f7dc63e669e31c91bd8206b66d3f49ba8cb0053159428162624887 size: 856
== pushed europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-dbt:2026-11-02-d5b428a
TAG=2026-11-02-d5b428a
```

## Transcript

```
# Reproduction of europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
# 2026-11-02T08:38:35Z on MINGW64_NT-10.0-26300

## 1. Digest recorded at push

$ gcloud artifacts docker images describe europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a --format=value(image_summary.digest)
C:\Users\matte\AppData\Roaming\uv\python\cpython-3.14-windows-x86_64-none\python.exe: can't open file 'C:\\c\\Users\\matte\\AppData\\Local\\Google\\Cloud SDK\\google-cloud-sdk\\lib\\gcloud.py': [Errno 2] No such file or directory
[exit 2]

## 2. First run

$ docker run --rm -v C:/Users/matte/OneDrive/Bureau/Albert School/M2/Data_Engineering_Cloud_Infrastructure/legacy_csv:/data/legacy_csv:ro -v C:/Users/matte/OneDrive/Bureau/Albert School/M2/Data_Engineering_Cloud_Infrastructure/repro:/data/out europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a ingestion/legacy_to_bronze.py --src /data/legacy_csv --out /data/out/run1 --ingest-date 2026-11-01
buyer                  100000 rows     1 objects    3,488,924 B csv    3,311,569 B parquet
carrier                     4 rows     1 objects          116 B csv        2,366 B parquet
cart                        0 rows     1 objects           40 B csv        2,727 B parquet
cart_items                  0 rows     1 objects           18 B csv        2,210 B parquet
category                    2 rows     1 objects           89 B csv        2,744 B parquet
customer               130766 rows     1 objects   13,252,341 B csv    8,177,804 B parquet  excluded: pwd
customer_payment       100000 rows     1 objects    4,277,837 B csv    3,977,808 B parquet
customer_shipping      200001 rows     1 objects    8,777,892 B csv    7,730,488 B parquet
daily_deals                 0 rows     1 objects           25 B csv        2,270 B parquet
discount                    0 rows     1 objects           47 B csv        2,787 B parquet
order_items            408560 rows    37 objects   10,373,925 B csv    5,433,240 B parquet
orders                 222644 rows    37 objects   13,335,140 B csv    7,720,588 B parquet
payment                222644 rows    37 objects   14,976,197 B csv    7,264,090 B parquet
payment_details        100000 rows     1 objects    9,481,730 B csv    5,040,840 B parquet  excluded: card_no, cvv
product                 42858 rows     1 objects   16,107,395 B csv    7,269,796 B parquet
product_images         186837 rows     1 objects   14,651,072 B csv    4,301,379 B parquet
product_reviews        111322 rows     1 objects    2,667,957 B csv    2,056,699 B parquet
returns                     0 rows     1 objects           34 B csv        2,679 B parquet
review                 111322 rows     1 objects   27,371,182 B csv   18,214,197 B parquet
review_images          119382 rows     1 objects    9,501,205 B csv    1,836,021 B parquet
seller                  30766 rows     1 objects    1,742,575 B csv    1,220,642 B parquet
seller_products         46593 rows     1 objects    2,206,695 B csv    1,393,631 B parquet
seller_reviews         111322 rows     1 objects    4,854,317 B csv    2,155,935 B parquet
shipment               408560 rows     1 objects   27,729,597 B csv    8,091,598 B parquet
shipping_details       200001 rows     1 objects   17,230,494 B csv    9,326,564 B parquet
subscription            50091 rows     1 objects    3,133,573 B csv    2,151,616 B parquet
wishlist_item           24810 rows     1 objects    1,130,185 B csv      957,849 B parquet

TOTAL 27 tables, 135 objects, 206,290,602 B csv -> 107,650,137 B parquet (0.52)
[exit 0]
$ fingerprint run1
6f81622f547c5bfeefff51d1519b6d09358eabe3aa4de9eb7305db443571c008 *-

## 3. Delete the image from this machine

$ docker rmi europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
Untagged: europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
Deleted: sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
[exit 0]

$ docker images | grep ytno-ingestion   (nothing below means it is gone)
(no ytno-ingestion image on this machine)

## 4. Pull it back by tag

$ docker pull europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
2026-11-02-d5b428a: Pulling from data-engineering-i2/dataeng/ytno-ingestion
484a1b1b49bc: Pulling fs layer
6b3846ed662c: Pulling fs layer
571ea48ed957: Pulling fs layer
a9769c2a6209: Pulling fs layer
57571b2aa1ea: Pulling fs layer
a5f14607e416: Pulling fs layer
a9769c2a6209: Already exists
57571b2aa1ea: Already exists
a5f14607e416: Already exists
44136fa355b3: Already exists
484a1b1b49bc: Already exists
6b3846ed662c: Already exists
571ea48ed957: Already exists
571ea48ed957: Pull complete
a9769c2a6209: Pull complete
6b3846ed662c: Pull complete
3dd27fedad4b: Download complete
57571b2aa1ea: Pull complete
a5f14607e416: Pull complete
484a1b1b49bc: Pull complete
Digest: sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
Status: Downloaded newer image for europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
[exit 0]

$ docker inspect --format {{index .RepoDigests 0}} europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a
europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion@sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
[exit 0]

## 5. Second run, same input

$ docker run --rm -v C:/Users/matte/OneDrive/Bureau/Albert School/M2/Data_Engineering_Cloud_Infrastructure/legacy_csv:/data/legacy_csv:ro -v C:/Users/matte/OneDrive/Bureau/Albert School/M2/Data_Engineering_Cloud_Infrastructure/repro:/data/out europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:2026-11-02-d5b428a ingestion/legacy_to_bronze.py --src /data/legacy_csv --out /data/out/run2 --ingest-date 2026-11-01
buyer                  100000 rows     1 objects    3,488,924 B csv    3,311,569 B parquet
carrier                     4 rows     1 objects          116 B csv        2,366 B parquet
cart                        0 rows     1 objects           40 B csv        2,727 B parquet
cart_items                  0 rows     1 objects           18 B csv        2,210 B parquet
category                    2 rows     1 objects           89 B csv        2,744 B parquet
customer               130766 rows     1 objects   13,252,341 B csv    8,177,804 B parquet  excluded: pwd
customer_payment       100000 rows     1 objects    4,277,837 B csv    3,977,808 B parquet
customer_shipping      200001 rows     1 objects    8,777,892 B csv    7,730,488 B parquet
daily_deals                 0 rows     1 objects           25 B csv        2,270 B parquet
discount                    0 rows     1 objects           47 B csv        2,787 B parquet
order_items            408560 rows    37 objects   10,373,925 B csv    5,433,240 B parquet
orders                 222644 rows    37 objects   13,335,140 B csv    7,720,588 B parquet
payment                222644 rows    37 objects   14,976,197 B csv    7,264,090 B parquet
payment_details        100000 rows     1 objects    9,481,730 B csv    5,040,840 B parquet  excluded: card_no, cvv
product                 42858 rows     1 objects   16,107,395 B csv    7,269,796 B parquet
product_images         186837 rows     1 objects   14,651,072 B csv    4,301,379 B parquet
product_reviews        111322 rows     1 objects    2,667,957 B csv    2,056,699 B parquet
returns                     0 rows     1 objects           34 B csv        2,679 B parquet
review                 111322 rows     1 objects   27,371,182 B csv   18,214,197 B parquet
review_images          119382 rows     1 objects    9,501,205 B csv    1,836,021 B parquet
seller                  30766 rows     1 objects    1,742,575 B csv    1,220,642 B parquet
seller_products         46593 rows     1 objects    2,206,695 B csv    1,393,631 B parquet
seller_reviews         111322 rows     1 objects    4,854,317 B csv    2,155,935 B parquet
shipment               408560 rows     1 objects   27,729,597 B csv    8,091,598 B parquet
shipping_details       200001 rows     1 objects   17,230,494 B csv    9,326,564 B parquet
subscription            50091 rows     1 objects    3,133,573 B csv    2,151,616 B parquet
wishlist_item           24810 rows     1 objects    1,130,185 B csv      957,849 B parquet

TOTAL 27 tables, 135 objects, 206,290,602 B csv -> 107,650,137 B parquet (0.52)
[exit 0]
$ fingerprint run2
6f81622f547c5bfeefff51d1519b6d09358eabe3aa4de9eb7305db443571c008 *-

## 6. Compare
$ diff manifests
manifests identical
run1 parquet fingerprint: 6f81622f547c5bfeefff51d1519b6d09358eabe3aa4de9eb7305db443571c008 *-
run2 parquet fingerprint: 6f81622f547c5bfeefff51d1519b6d09358eabe3aa4de9eb7305db443571c008 *-
OUTPUT IDENTICAL
```

## Retention policy, executed

ADR-0006 keeps the 3 newest dated tags per image. To execute it on a real
case, we pushed a tag outside the scheme (`retention-test`) and ran
`scripts/prune_images.sh`, first as a dry run, then with `--apply`:

```
$ gcloud artifacts docker tags list ytno-ingestion   (before)
Listing items under project data-engineering-i2, location europe-west1, repository dataeng.

TAG                 IMAGE                                                                   DIGEST
2026-11-02-d5b428a  europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion  sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
retention-test      europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion  sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad

$ bash scripts/prune_images.sh   (dry run)
== europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion
  delete retention-test
  gcloud artifacts docker tags delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:retention-test --quiet
  keep   2026-11-02-d5b428a
  delete untagged sha256:1b75c978f8dd6c9cdf921f99a99c420e8282f0c95b71f3af769eb6cb7742d4be
  gcloud artifacts docker images delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion@sha256:1b75c978f8dd6c9cdf921f99a99c420e8282f0c95b71f3af769eb6cb7742d4be
 --quiet
  delete untagged sha256:29fa379bb446880774eb6a3e8b0b19865cb0772374069fcff787ad3d350cc852
  gcloud artifacts docker images delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion@sha256:29fa379bb446880774eb6a3e8b0b19865cb0772374069fcff787ad3d350cc852 --quiet
== europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-dbt
  keep   2026-11-02-d5b428a
  delete untagged sha256:54d9340f842f27f8279ea97737a9100b5cdef5050e62e2a0ab29fc93696a587d
  gcloud artifacts docker images delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-dbt@sha256:54d9340f842f27f8279ea97737a9100b5cdef5050e62e2a0ab29fc93696a587d
 --quiet
  delete untagged sha256:7f78be9a1f30ad8482a02f4b3c0be6382d0a04bb8e5a4853f023fc28d489525a
  gcloud artifacts docker images delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-dbt@sha256:7f78be9a1f30ad8482a02f4b3c0be6382d0a04bb8e5a4853f023fc28d489525a --quiet
(dry run: nothing deleted; re-run with --apply)

$ bash scripts/prune_images.sh --apply
== europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion
  delete retention-test
  gcloud artifacts docker tags delete europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion:retention-test --quiet
ERROR: (gcloud.artifacts.docker.tags.delete) PERMISSION_DENIED: Permission 'artifactregistry.tags.delete' denied on resource '//artifactregistry.googleapis.com/projects/data-engineering-i2/locations/europe-west1/repositories/dataeng/packages/ytno-ingestion/tags/retention-test' (or it may not exist). Remediate access with this Troubleshooter URL or share it with your administrator - https://console.cloud.google.com/iam-admin/troubleshooter/summary;errorId=CiQwMWExOWI2ZC00N2M5LTczMTUtYjJlMS1iNTdjM2QyYzM0NjASdHByb2plY3RzL2RhdGEtZW5naW5lZXJpbmctaTIvbG9jYXRpb25zL2V1cm9wZS13ZXN0MS9yZXBvc2l0b3JpZXMvZGF0YWVuZy9wYWNrYWdlcy95dG5vLWluZ2VzdGlvbi90YWdzL3JldGVudGlvbi10ZXN0 . This command is authenticated as ymartini@albertschool.com which is the active account specified by the [core/account] property.
- '@type': type.googleapis.com/google.rpc.ErrorInfo
  domain: artifactregistry.googleapis.com
  metadata:
    error_info_id: CiQwMWExOWI2ZC00N2M5LTczMTUtYjJlMS1iNTdjM2QyYzM0NjASdHByb2plY3RzL2RhdGEtZW5naW5lZXJpbmctaTIvbG9jYXRpb25zL2V1cm9wZS13ZXN0MS9yZXBvc2l0b3JpZXMvZGF0YWVuZy9wYWNrYWdlcy95dG5vLWluZ2VzdGlvbi90YWdzL3JldGVudGlvbi10ZXN0
    permission: artifactregistry.tags.delete
    resource: projects/data-engineering-i2/locations/europe-west1/repositories/dataeng/packages/ytno-ingestion/tags/retention-test
    troubleshooter_url: https://console.cloud.google.com/iam-admin/troubleshooter/summary;errorId=CiQwMWExOWI2ZC00N2M5LTczMTUtYjJlMS1iNTdjM2QyYzM0NjASdHByb2plY3RzL2RhdGEtZW5naW5lZXJpbmctaTIvbG9jYXRpb25zL2V1cm9wZS13ZXN0MS9yZXBvc2l0b3JpZXMvZGF0YWVuZy9wYWNrYWdlcy95dG5vLWluZ2VzdGlvbi90YWdzL3JldGVudGlvbi10ZXN0
  reason: IAM_PERMISSION_DENIED

$ gcloud artifacts docker tags list ytno-ingestion   (after)
Listing items under project data-engineering-i2, location europe-west1, repository dataeng.

TAG                 IMAGE                                                                   DIGEST
2026-11-02-d5b428a  europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion  sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
retention-test      europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-ingestion  sha256:fdb5c040ef525b152f618e9913ebc10aafb21cdb6730bf3456732e93835204ad
```

**Result:** the policy selected the right tag, and the deletion was **refused**:
our accounts can push to the teaching team's repository `dataeng` but hold no
`artifactregistry.tags.delete`. `retention-test` is still there. Two findings:

1. **Retention on this repository can only be executed by its owner.** Asked
   of the teaching team; until then, our policy is enforced by not pushing:
   the release script only ever pushes `<date>-<sha>` tags.
2. **The dry run caught a dangerous bug.** The first version of the script
   also deleted "untagged" versions, and listed four (`1b75…`, `29fa…`,
   `54d9…`, `7f78…`). They were the platform manifests and build attestations
   *inside* our two tagged images. Deleting them would have broken both
   images. That step is removed; untagged versions belong to the repository's
   own cleanup policy.
