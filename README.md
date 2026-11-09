# Albert's Marketplace data platform

The data platform of **Albert's Marketplace**, a European online marketplace
for beauty products (the case study of the Data Engineering & Cloud
Infrastructure course, MSA-DAT09-02, Albert School). Group `ytno`.

**What it does.** Every day, without anyone at the keyboard, it copies the
shop's orders, products, reviews and addresses from its PostgreSQL database
and its live clickstream from Kafka into a lake on Cloud Storage (bronze),
loads them into BigQuery, and rebuilds a cleaned silver layer and two star
schemas in gold with dbt. Passwords and card numbers never leave the shop;
customers' personal data never reaches gold.

**Who it is for.**
- The **ML team**, who forecast demand from units sold per product, per
  country, per day (`ytno_gold.fct_daily_demand`).
- The **analysts**, who need one agreed revenue figure instead of one per
  report, without querying the database that takes customers' orders
  (`ytno_gold.fct_order_items`).

**How it runs.** An Airflow DAG, `ytno_daily`, runs it once a day:

```
[ingest_postgres, ingest_clickstream] >> load_warehouse >> dbt_silver >> dbt_gold
```

Gold is only rebuilt when every silver test passed; a task that fails for the
last time posts an alert to the group's Discord. The infrastructure is
declared in Terraform, every resource carries the cost labels, and personal
columns are protected by policy tags.

**Demo video:** *link added before the defence.*

**Start here:** [architecture and diagram](docs/architecture.md) ·
[decisions (ADRs)](docs/adr/README.md) · [run it on a new machine](#run-it-on-a-new-machine) ·
[run it on a schedule](orchestration/README.md) · [when it fails](docs/runbooks/failed-run.md)

## Team

| Name | GitHub | Role |
|---|---|---|
| Yannick Martini | YannickMartini-hub | Architecture, bronze layout, ingestion, warehouse, dbt, images, FinOps measurements, governance (L01–L06, L09, L10) |
| Tom Bouillaguet | tbouillaguet-max | Infrastructure as code: Terraform, remote state, CI (L08) |
| Oussama Oubenal | ooubenal-code | Orchestration: the Airflow DAG, quality gate, alerting, back-fill, runbook (L07); checks of bronze (L02) and of policy tags in production (L10) |
| Nissrine Ifegh | niss-if | Cost attribution and FinOps (L09) |

Who defends which decision at the oral: [docs/adr/README.md](docs/adr/README.md#who-defends-which-decision).

## Run it on a new machine

For a teammate with **nothing installed but Docker**. Every job runs from its
image; nothing else needs Python, dbt or any library. About 15 minutes.

**1. Install three things.** [Docker Desktop](https://www.docker.com/products/docker-desktop/)
(start it: the whale icon must stop moving), the
[Google Cloud CLI](https://cloud.google.com/sdk/docs/install) (Windows: tick
*Bundled Python*, then open a **new** terminal), and Git. On Windows, run every
command below in **Git Bash**.

**2. Sign in to Google Cloud, once.** Use your `@albertschool.com` account.

```bash
gcloud auth login
gcloud config set project data-engineering-i2
gcloud auth application-default login                         # credentials the jobs use
gcloud auth configure-docker europe-west1-docker.pkg.dev       # lets Docker pull our images
```

Check: `gcloud auth application-default print-access-token | head -c 12`
prints something starting with `ya29.`.

**3. Get the code and your settings.**

```bash
git clone https://github.com/Team-Data-Eng-cloud-inf/de-inter2M2-yannick-tom-nissrine-oussama.git
cd de-inter2M2-yannick-tom-nissrine-oussama
cp .env.example .env          # then set PGPASSWORD=postgres in .env; never commit .env
```

**4. Pull the images.** The current tag is in `scripts/images-in-use.txt`, or
the newest in `gcloud artifacts docker tags list europe-west1-docker.pkg.dev/data-engineering-i2/dataeng/ytno-dbt`.

```bash
REG=europe-west1-docker.pkg.dev/data-engineering-i2/dataeng
TAG=2026-11-02-d5b428a
docker pull $REG/ytno-ingestion:$TAG
docker pull $REG/ytno-dbt:$TAG
```

**5. Run the dbt build** (needs nothing else running):

```bash
MSYS_NO_PATHCONV=1 docker run --rm \
  -v "$APPDATA/gcloud:/home/app/.config/gcloud:ro" \
  $REG/ytno-dbt:$TAG build
```

It ends with `Done. PASS=… ERROR=0`. On macOS or Linux, replace
`$APPDATA/gcloud` with `$HOME/.config/gcloud` and drop `MSYS_NO_PATHCONV=1`.

**6. Run the ingestion** (needs the company's stack running:
`git clone https://github.com/TangoAI-AlbertSchool-Data-Eng-Cloud/albert-marketplace.git`,
then `docker compose up -d` in it):

```bash
MSYS_NO_PATHCONV=1 docker run --rm --env-file .env \
  -e PGHOST=host.docker.internal -e KAFKA_BOOTSTRAP_SERVERS=host.docker.internal:29092 \
  -v "$APPDATA/gcloud:/home/app/.config/gcloud:ro" \
  -v "$(pwd -W)/ingestion/state:/app/ingestion/state" \
  $REG/ytno-ingestion:$TAG ingestion/sync_postgres.py
```

`host.docker.internal` is how a container reaches the company's database on
your machine. The `state` folder is mounted so the cursors survive the
container.

**If something fails:** `Cannot connect to the Docker daemon` → start Docker
Desktop. `403` or `denied` on pull → step 2 again, with your school account.
`could not find default credentials` → `gcloud auth application-default login`.

## What was built, lesson by lesson

| Lesson | What is in the repository | Read first |
|---|---|---|
| L01 · Architecture | Data-flow matrix, two-tier architecture, star schema sketch | [architecture](docs/architecture.md), [data flows](docs/data-flows.md), [ADR-0001](docs/adr/0001-target-architecture.md) |
| L02 · Object storage | Bronze bucket in `europe-west1`, partitioned Parquet, lifecycle, access, data dictionary | [ADR-0002](docs/adr/0002-bronze-layout.md), [data dictionary](docs/data-dictionary.md), [iam](infra/iam.md) |
| L03 · Ingestion | Connector (7 tables, secret columns blocked), hand-written extractor, Kafka consumer with a dead-letter queue | [ingestion](ingestion/README.md), [failure modes](docs/ingestion-failure-modes.md), [ADR-0003](docs/adr/0003-ingestion-modes.md) |
| L04 · Warehouse | Bronze in native BigQuery tables, partitioning and clustering measured, daily-demand materialised view, 1 GiB cap | [warehouse tuning](docs/warehouse-tuning.md), [ADR-0004](docs/adr/0004-warehouse-pricing.md), [slow-query runbook](docs/runbooks/slow-query.md) |
| L05 · dbt | Silver and gold in `transform/`, a test per grain, relationships across the star | [acceptance criteria](docs/acceptance-criteria.md), [lineage](docs/lineage.md), [ADR-0005](docs/adr/0005-materialisations.md) |
| L06 · Images | `ytno-ingestion` and `ytno-dbt`, pinned, tagged `<date>-<sha>`, reproduced byte for byte | [reproduce](docs/reproduce.md), [ADR-0006](docs/adr/0006-image-tags.md) |
| L07 · Orchestration | The daily DAG, idempotent tasks, Discord alert, a gate that locks gold, a back-fill | [orchestration](docs/orchestration.md), [failed-run runbook](docs/runbooks/failed-run.md), [ADR-0007](docs/adr/0007-idempotency.md) |
| L08 · Terraform | Bucket, datasets and service account as code, remote state, `fmt` and `validate` in CI, a caught drift | [infra](docs/infra.md), [ADR-0008](docs/adr/0008-remote-state.md) |
| L09 · FinOps | Label convention on every resource and dbt job, largest cost, one measured saving, ledger | [costs](docs/costs.md), [ADR-0009](docs/adr/0009-cost-attribution.md) |
| L10 · Governance | A class and an owner for every column, access matrix, policy tags, a tested erasure | [governance](docs/governance.md), [erasure runbook](docs/runbooks/erasure.md), [ADR-0010](docs/adr/0010-data-classification.md) |

## How we work

- **Every change goes through a pull request,** reviewed by another member
  before it reaches `main`.
- **One decision, one ADR** in `docs/adr/`. Every member writes at least one. At
  the oral defence, each of you defends a technical choice unprepared.
- **The commit history is graded.** Commit in small steps, with messages that
  say why.
- **Never commit secrets:** no `.env` files, no service-account keys.
  `.gitignore` blocks the usual names; it cannot catch everything.
- **Keep `docs/architecture.md` current.** It is the diagram you present at the
  defence.

## Layout

```
docs/
  architecture.md    target architecture and medallion layers
  data-flows.md      data-flow matrix
  adr/               architecture decision records
  model/             dimensional model sketches
  runbooks/          what to do when a query is slow, a run fails, a customer asks to be erased
ingestion/           from L03: pipelines into bronze, and their Dockerfile (L06)
warehouse/           from L04: BigQuery load, tuning and measurements
transform/           from L05: the dbt project, and its Dockerfile (L06)
scripts/             from L06: release, reproduce and prune the images
orchestration/       from L07: the Airflow DAG
infra/               from L02: lifecycle and access; from L08: Terraform
finops/              from L09: cost measurement scripts and their outputs
governance/          from L10: classification, policy tags, erasure and audit scripts
```

## Data

The source system is Albert's Marketplace's company repo (link on the course
site). Its data is synthetic or derived from public datasets; its licence and
attribution are stated there.

## Ownership

**No licence is granted for this repository.**
- **The template:** this README, the `docs/` templates and the folder structure
  remain the course author's intellectual property. Do not reuse them outside
  the course.
- **Your work:** what your group writes here belongs to your group.
