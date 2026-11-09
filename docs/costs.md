# Costs

What the platform costs per month, from published prices. Extended every
lesson. Lesson 9 adds who each cost belongs to (labels), our largest cost, one
measured saving and the ledger: [jump to lesson 9](#lesson-9-who-the-spend-belongs-to).

## Prices used

Read on **2026-11-01** from the
[Cloud Storage pricing page](https://cloud.google.com/storage/pricing),
single-region bucket, flat namespace, in USD, and **confirmed for
`europe-west1` on 2026-11-03**: with the region selector set to Belgium
(europe-west1) and the Monthly view, storage reads $0.02 / $0.01 / $0.004 /
$0.0012 per GiB-month, the same figures as below. Operation and retrieval
charges are not set per region: the page gives one table for every
single-region bucket, which is the one used here.

| Item | Standard | Nearline | Coldline | Archive |
|---|---:|---:|---:|---:|
| Storage, per GiB-month | $0.020 | $0.010 | $0.004 | $0.0012 |
| Class A ops (write, list, change class), per 1,000 | $0.005 | $0.01 | $0.02 | $0.05 |
| Class B ops (read), per 1,000 | $0.0004 | $0.001 | $0.01 | $0.05 |
| Retrieval, per GiB read | $0 | $0.01 | $0.02 | $0.05 |
| Minimum storage duration | none | 30 days | 90 days | 365 days |

- **No free tier here:** the Always Free storage and operations apply only to
  `us-west1`, `us-central1` and `us-east1`, not to `europe-west1`.
- **Soft-deleted objects are billed** like live ones, for the 7 days our
  bucket keeps them.

## Lesson 2: the bronze bucket

`gs://data-engineering-i2-ytno-bronze`, `europe-west1`, created 2026-11-01.

What is in it: the legacy export, 27 tables, **135 objects, 107,656,933 bytes =
0.100 GiB** (from the load's `manifest.json`).

| Cost | Calculation | Amount |
|---|---|---:|
| Storage, month 1 (Standard) | 0.100 GiB × $0.020 | **$0.0020 / month** |
| Upload, once | 135 Class A ops × $0.005 / 1,000 | $0.0007 |
| Reads | a full read of bronze = 135 Class B ops × $0.0004 / 1,000 | $0.00005 per full read |
| Lifecycle transitions, once each | 135 ops × $0.01, $0.02, $0.05 / 1,000 at day 30, 90, 365 | $0.0014, $0.0027, $0.0068 |
| Storage after day 30 / 90 / 365 | 0.100 GiB × $0.010 / $0.004 / $0.0012 | $0.0010 / $0.0004 / $0.0001 per month |

**Total for lesson 2: about $0.002 a month**, plus under a cent once for the
upload. Every line rounds to zero; what matters is which line moves when the
data grows.

## If the data were a hundred times larger

10 GiB instead of 0.1 GiB, same layout:

- **Storage** grows in proportion: $0.20 a month in Standard, still negligible.
- **Operations do not**, because month partitions keep the object count the
  same (37 per time-based table); the files just become larger, which is what
  Parquet wants. With day partitions we would have ~2,000 objects per table at
  ~1 MB each, and with day + product the operations bill would grow first:
  exercise 1 already showed writes costing 48× a month of storage.
- **Retrieval becomes the line to watch.** After 30 days bronze is in
  Nearline, after 90 in Coldline. A full backfill reading 10 GiB from Coldline
  costs $0.20 in retrieval, and an object deleted before its minimum duration
  is billed as if it had stayed. If we expect to replay bronze often, the
  lifecycle rule should start later, not earlier.

## Lesson 9: who the spend belongs to

Everything below was measured on **2026-11-08**, signed in as
`ymartini@albertschool.com`, on `data-engineering-i2`. Raw outputs:
[`finops/results/`](../finops/results/), produced by
[`finops/measure.py`](../finops/measure.py) and
[`finops/dbt_runs.py`](../finops/dbt_runs.py) (read-only, re-runnable).

**Our bill in money is zero, and we did not use it.** No billing view was
given to our group: the only billing tables visible in the project are other
students' copies of the demo's generated bill (`l09_*` datasets). Every figure
below therefore comes from `INFORMATION_SCHEMA.JOBS` (bytes processed and
billed per job, no lag, kept 180 days), from `__TABLES__` (bytes stored) and
from listing the buckets. Like the export, `JOBS` has no row for a day on which
nothing ran; our queries zero-fill against a date range, so a quiet day reads
0 and is not skipped.

### 1. The label convention

Four keys, on every resource that takes labels, and on every BigQuery job dbt
runs.

| Key | Values | Why it exists | Who reads it |
|---|---|---|---|
| `team` | `ytno` | The project is shared by about twenty groups. Without it, our lines cannot be told from theirs: it answers "who do I ask about this cost?" | whoever reads the bill |
| `environment` | `lab` | So that course experiments are never summed with production. Everything is `lab` today; a production copy would be the first `prod` | whoever compares months |
| `pipeline` | `ytno-daily`, `terraform` | Which workload caused the cost, not which resource: the bucket, the three datasets and every dbt job belong to the one DAG of lesson 7. The state bucket serves Terraform | whoever asks "what does the pipeline cost?" |
| `layer` | `bronze`, `warehouse`, `silver`, `gold`, `terraform-state` (+ `ops` and `test` on jobs) | Each layer has a different cost driver and fix: bronze is storage (lifecycle), silver and gold are analysis (partitions, materialisation). It turns a SKU line into the medallion step to work on (ADR-0001) | whoever optimises |

- **Dropped: `lesson`.** The bucket and `ytno_warehouse` carried
  `lesson = l02 / l04` since they were made. No cost question is answered by
  it, git history already says when, and a fifth key is the first one people
  stop filling in.
- **Where it is applied:**
  - Terraform, once for the whole configuration: `default_labels` in
    [`providers.tf`](../infra/terraform/providers.tf) sets `team`,
    `environment` and `pipeline` on every resource, including resources added
    later; `layer` is set on each one in [`main.tf`](../infra/terraform/main.tf).
  - The state bucket, which Terraform does not manage, by
    [`create-state-bucket.sh`](../infra/scripts/create-state-bucket.sh).
  - dbt: `+labels` in [`dbt_project.yml`](../transform/dbt_project.yml) on
    every table and view, and `query-comment` with `job-label: true`
    ([`ytno_query_comment.sql`](../transform/macros/ytno_query_comment.sql)),
    which labels **every query job** with the four keys plus `invocation_id`
    (one `dbt build`) and `node_id` (one model or test).
- **Applied on 2026-11-08** from Yannick's laptop, Terraform 1.16.4, provider
  8.10.0: `terraform plan` printed `Plan: 0 to add, 4 to change, 0 to destroy.`
  (silver and gold gain four labels; bronze and the warehouse lose `lesson` and
  gain `pipeline`), `terraform apply` printed `Apply complete! Resources: 0
  added, 4 changed, 0 destroyed.`, and the next `plan` printed `No changes.
  Your infrastructure matches the configuration.` The state bucket was
  relabelled with `gcloud storage buckets update … --update-labels=…
  --remove-labels=lesson` the same evening.
- **Why jobs too:** BigQuery bills analysis per job, not per dataset. A label
  on `ytno_gold` reaches the storage line of the bill, never the query lines;
  only a job label does. Our largest cost (section 4) is query jobs.
- **Labels apply from the moment they are set, never backwards.** Billing
  lines already written keep the labels the resource had then.

**What is already unattributable:**

- **Every query we ran before 2026-11-08**: 2,021 jobs, 20.2 GiB processed and
  25.0 GiB billed between 2026-11-01 and 2026-11-07 carried **no label at all**
  (`measure.py` §3). Inside BigQuery they can still be traced to a person
  (`user_email`, for 180 days), never to a pipeline; in a billing export they
  are blank lines forever.
- **`ytno_silver` and `ytno_gold`** had no labels from L05 to L09: their storage
  for that week is unattributable.
- **The scheduled pipeline stays unlabelled until its image is rebuilt.** The
  DAG mounts `transform/models` and `transform/tests` over the dbt image, but
  `dbt_project.yml` and `macros/` come from the image built on 2026-11-02, which
  has neither the query comment nor the labels. The two labelled runs of
  2026-11-08 were run with `transform/dbt.sh`, which mounts the whole folder.
  Releasing a new `ytno-dbt` image (`scripts/release_images.sh`) and pointing
  the DAG at it closes this.
- **`load_warehouse`'s jobs** (`bq load` and a row count per table) carry no
  label. Batch loads are free; the 7 row counts are billed at BigQuery's
  10 MiB minimum each, about 70 MiB a day.
- **Data Catalog resources take no labels** (lesson 10): the taxonomy and its
  policy tags cannot carry the convention. They cost nothing.
- **Nothing enforces the convention.** A resource made in the console, or a
  query run by hand, has no label. Only an organisation policy on tags could
  refuse it, and we have no organisation (ADR-0009).

### 2. A budget alert, and what it does not do

**What exists.** The project is paid by billing account `0192F3-70E18D-2F5B30`
(`gcloud billing projects describe data-engineering-i2`, 2026-11-08). The
course says the project has a budget, created before we logged in. **We cannot
see it, nor add a threshold to it:**

| Tried on 2026-11-08 | Result |
|---|---|
| `gcloud billing budgets list --billing-account=…` | `API [billingbudgets.googleapis.com] not enabled on project`. Enabling an API on the cohort's shared project is not ours to do: we answered no |
| Console, Billing → Budgets & alerts | "You need additional access": `billing.accounts.get`, `billing.budgets.list`, `billing.resourceAssociations.list` missing; the role that holds them is Billing Account Viewer |

**Who it reaches.** A budget's default alerts go by email to the billing
account's administrators and users: the teaching team, **not anyone in our
group**. We say so rather than claim an alert we have not seen.

We did not request Billing Account Viewer, on purpose: that role reads the
whole billing account, every group's spend included, which is wider than
anything we need (lesson 9: each group reads a view of its own rows, not the
table). The narrow fix belongs to the billing account's owners: an alert on
our share, sent to **Yannick Martini** (`ymartini@albertschool.com`), the
group's cost owner.

**The threshold we would set:** 50 %, 90 % and 100 % of the budget, filtered on
the label `team = ytno` (the labels of section 1 are what makes that filter
possible), otherwise on the project.

**What it does not do: a budget alert does not stop anything.** It sends an
email at each threshold; we could pass 100 % by any amount and nothing would
be refused.

**What does refuse, in our platform:** `maximum_bytes_billed = 1 GiB` on every
dbt query (`transform/profiles.yml`, ADR-0004) and on the FinOps scripts. A
query that would scan more is rejected before it runs: tested in lesson 4. It
caps one query, not the day: 74 queries a build are each allowed 1 GiB. A cap
on the whole project (a quota on query bytes per day, or disabling billing
from a Pub/Sub budget notification) needs project or billing rights we do not
have, and disabling billing would stop every group's work on the project, not
only ours.

### 3. Our largest cost, its SKU and its shape

Over the 30 days to 2026-11-08, in units:

| SKU | What drives it | Our quantity | At the published price |
|---|---|---:|---:|
| **BigQuery Analysis (europe-west1)** | bytes billed by query jobs | **25.0 GiB billed** (20.2 GiB processed), 2,021 jobs | $0.18 |
| BigQuery Active Logical Storage | bytes kept in our 3 datasets | 0.46 GiB | $0.009 a month |
| Cloud Storage Standard, europe-west1 | bytes in our 2 buckets | 0.216 GiB | $0.004 a month |

**The largest is BigQuery analysis, about twenty times our storage.** It is
inside the free tier (1 TiB a month), so it costs €0.00; but the free tier is
per billing account, and this one is shared by the whole cohort, so "free" only
holds while all groups together stay under 1 TiB.

**Its shape, per day, is a spike** (`measure.py` §1, zero-filled):

| Day | Queries | GiB processed | GiB billed |
|---|---:|---:|---:|
| 2026-10-10 to 2026-10-31 | 0 | 0 | 0 |
| 2026-11-01 | 115 | 1.15 | 1.53 |
| 2026-11-02 | 304 | 2.69 | 3.68 |
| 2026-11-03 to 2026-11-05 | 0 | 0 | 0 |
| **2026-11-06** | **1,519** | **16.39** | **19.81** |
| 2026-11-07 | 0 | 0 | 0 |

The spikes are working sessions, not the schedule: L05's builds (1-2 Nov) and
L07's fire drills and back-fill (6 Nov: ten sessions in one afternoon, two of
them several builds back to back). Since then the DAG has not run (no load job on
7 or 8 Nov). The days at zero are real zeros, filled in: read by position, the
series would have put 6 November on the 3rd.

**Per build, the shape is a slope.** The same `dbt build`, same code, scanned
more every day:

| Build | MiB processed |
|---|---:|
| 2026-11-02 09:38 | 640.3 |
| 2026-11-06 15:30 | 739.5 |
| 2026-11-08 20:13 | 827.0 |

The cause is bronze's `product` table: the connector lands the full catalogue
on every run (ADR-0003), so bronze holds one more 42,858-row snapshot per day
(10 so far, 164 MiB in `ytno_warehouse.product`), and `stg_product` reads all
of them to keep the newest. That is the shape to watch, because it grows
whether anyone works or not.

**Why billed exceeds processed:** BigQuery bills at least 10 MiB per query. A
build is 74 queries, so its floor is 740 MiB billed, whatever it reads. Many
small queries over small tables cost more than their bytes.

### 4. One optimisation: silver's three heaviest views stored as tables

`dbt_runs.py` traced the bytes of a build to its nodes: **77 % of a build's
bytes were tests**, and the heaviest tests read silver views. A view is a
stored query: each test that reads `stg_product` re-runs its deduplication
over every catalogue snapshot (38 MiB for one `not_null`), only to look at
42,858 rows. Three views were read 17 times per build between them (4 tests and 1 model, 5 and 2, 4 and 1):
`stg_product`, `stg_order_items` and `int_orders_deduplicated`. They are now
tables (one `config` line in each model, ADR-0005 amended).

| | Before | After |
|---|---:|---:|
| What we measured | bytes of one full `dbt build`, 74 queries, same data | same |
| Run | 2026-11-08 20:13 UTC, `invocation_id` aa63004c… | 2026-11-08 20:15 UTC, `invocation_id` 9ee41e6b… |
| MiB processed | 827.0 | **515.5 (−37.7 %)** |
| of which tests | 635.1 | **274.6 (−56.8 %)** |
| MiB billed | 1,118.0 | **903.0 (−19.2 %)** |
| At $7.50 / TiB billed | $0.0080 a build | $0.0065 a build |
| A daily build for 30 days | 32.8 GiB, $0.24 | 26.5 GiB, $0.19 |
| Extra storage | | 36.7 MiB of silver tables: $0.0007 a month |

Both runs were two minutes apart on the same bronze, so the difference can only
come from the change. Billed falls less than processed because of the 10 MiB
floor: at 903 MiB billed for 74 queries, the build is now close to its floor of
740 MiB, so **the next saving is fewer queries, not fewer bytes** (for example
grouping the `not_null` tests of a model into one).

**What would tell us we were wrong.** We will read `mib_processed` and
`mib_by_tests` of the next scheduled builds from `finops/dbt_runs.py` (job
history, no billing lag), once the DAG runs this code: the models are mounted,
so the materialisation applies from the first run after `git pull` on the
Airflow machine. It is trustworthy from the first scheduled day whose
`dbt_silver` and `dbt_gold` both succeed. **We were wrong if** a scheduled build
on the same volume still processes more than about 600 MiB, or if its tests
still read more than 300 MiB: that would mean the pipeline did not pick up the
change, or that the bytes only moved into building the tables. And the slope is
**not** fixed: `stg_product` still reads every snapshot once per build
(83.5 MiB today, about +8 MiB a day). If a build is back above 827 MiB within
about five weeks, the snapshots, not the tests, are the problem to solve next
(keep only the latest snapshots in `ytno_warehouse`, or make `stg_product`
incremental).

### 5. The ledger

One row per resource we own. Prices in USD, read on the date shown.

| Resource | What it is | What drives its cost | Unit price | Price read | Our quantity (2026-11-08) | Estimate a month |
|---|---|---|---|---|---|---:|
| `gs://data-engineering-i2-ytno-bronze` | Bronze landing zone (L02) | GiB stored; then class A/B operations | $0.020 / GiB-month Standard; $0.005 / 1,000 writes | 2026-11-01, confirmed for europe-west1 2026-11-03 (above) | 0.216 GiB, 349 objects, + 7 days of soft-deleted copies | $0.0043 |
| `gs://data-engineering-i2-ytno-tfstate` | Terraform state (L08), versioned | GiB stored, all versions | $0.020 / GiB-month | 2026-11-01 | 0.03 MiB, 14 versions | $0.0000 |
| `ytno_warehouse` | Bronze working set, reloaded daily (L04, L07) | GiB stored | $0.020 / GiB-month active logical, first 10 GiB free | 2026-09-29 (course, lesson 9) | 400.7 MiB, of which 106.9 MiB are lesson 4 experiments nothing reads (`orders_p`, `orders_pd`, `order_items_p`, `review_c`, `mv_daily_demand`) | $0.0078 |
| `ytno_silver` | dbt staging and intermediate (L05) | GiB stored (tables since L09); bytes read by the views | $0.020 / GiB-month | 2026-09-29 (course) | 36.7 MiB in 3 tables, 7 views | $0.0007 |
| `ytno_gold` | dbt marts (L05) | GiB stored | $0.020 / GiB-month | 2026-09-29 (course) | 33.6 MiB | $0.0007 |
| BigQuery analysis: the daily `dbt build` | `dbt_silver` + `dbt_gold` (L07) | bytes billed, 10 MiB minimum per query | $7.50 / TiB, first TiB a month free | 2026-11-01 (ADR-0004) | 903 MiB billed per build | $0.19 |
| BigQuery analysis: `load_warehouse` | 7 loads + 7 row counts a day (L07) | loads free; counts at the 10 MiB minimum | $7.50 / TiB | 2026-11-01 (ADR-0004) | about 70 MiB a day | $0.015 |
| Images `ytno-ingestion`, `ytno-dbt` in Artifact Registry `dataeng` | Pipeline images (L06) | GiB stored; pulls in the same region are free | $0.10 / GiB-month, first 0.5 GiB per billing account free | 2026-11-08, [pricing page](https://cloud.google.com/artifact-registry/pricing) | 0.420 GiB: `ytno-dbt` 288,546,964 bytes, `ytno-ingestion` 162,450,627 bytes, one version each (2026-11-02, `gcloud artifacts docker images list`). The repository is shared, so the free 0.5 GiB is already used by the cohort (1,077 MB before our push, ADR-0006) | $0.042 |
| Airflow, Kafka, Postgres | Docker on a member's laptop (L03, L07) | not on any cloud bill: the laptop's power and time | n/a | n/a | 1 laptop | $0 cloud |
| **Total** | | | | | | **about $0.26** |

Two things the ledger shows that no single lesson did. **Our largest stored
item is not data: it is the two images** (0.42 GiB, against 0.22 GiB of bronze
and 0.46 GiB in BigQuery), and the only storage line not covered by a free tier
in practice. And **analysis is three quarters of the total** ($0.19 of $0.26),
which is why section 4 optimised a build and not a bucket.

The BigQuery and analysis lines sit inside free tiers shared with the whole
cohort. Not
ours, so not in the ledger: the billing account, the project's budget, the
`dataeng` repository itself and the other groups' datasets.

## Change log

| Lesson | What was added |
|---|---|
| L02 | Prices, bronze bucket storage and operations, ×100 scenario |
| L02 | Storage prices confirmed for `europe-west1` on the pricing page (2026-11-03) |
| L09 | Label convention, what is unattributable, budget alert, largest cost (SKU and shape), one measured optimisation, the ledger |
