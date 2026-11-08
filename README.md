# Albert's Marketplace data platform: group repo

This repository is your group's data platform for **Albert's Marketplace**, the
fictional European beauty marketplace of the Data Engineering & Cloud
Infrastructure course (MSA-DAT09-02, Albert School).

It starts almost empty. Every lesson adds a layer on top of the previous one. By
the end of the course it holds the platform your group defends orally:
- ingestion
- a bronze, silver and gold warehouse
- containerised jobs and orchestration
- infrastructure as code
- cost controls and a security baseline

## Team

| Name | GitHub | Role |
|---|---|---|
| Yannick Martini | YannickMartini-hub | |
| Tom Bouillaguet | tbouillaguet-max | |
| Oussama Oubenal | ooubenal-code | |
| Nissrine Ifegh | niss-if | |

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

## How this repo grows

| Lesson | What your group adds | Where |
|---|---|---|
| L01 · Architecture decision frame | Data-flow matrix, first ADR, architecture diagram v1, star schema sketch | `docs/` |
| L02 · Object storage foundations | Bronze layer on Cloud Storage, data dictionary v1 | `docs/` |
| L03 · Batch, streaming, CDC | Ingestion pipelines | `ingestion/` |
| L04 · SQL warehouses | Warehouse tables, three costed queries | `docs/` |
| L05 · dbt and the medallion pattern | Silver and gold models, tests | `transform/` |
| L06 · Packaging data jobs | Dockerfiles for the ingestion job and dbt | `ingestion/`, `transform/` |
| L07 · Airflow | A scheduled DAG | `orchestration/` |
| L08 · Terraform | The platform as code, `terraform plan` in CI | `infra/`, `.github/workflows/` |
| L09 · FinOps | Labels, a budget alert, one measured optimisation | `infra/`, `docs/` |
| L10 · Security and governance | Least-privilege access, PII redaction, data classification | `infra/`, `transform/`, `docs/` |

Starter files for later lessons arrive as **pull requests** opened by the
teaching team. Review and merge them like any other change.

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
ingestion/           from L03: pipelines into bronze, and their Dockerfile (L06)
warehouse/           from L04: BigQuery load, tuning and measurements
transform/           from L05: the dbt project, and its Dockerfile (L06)
scripts/             from L06: release, reproduce and prune the images
orchestration/       from L07
infra/               from L08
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
