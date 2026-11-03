# ADR-0006: Tag images `<UTC date>-<git short sha>` in the course's Artifact Registry, keep the 3 newest

- **Status:** accepted
- **Date:** 2026-11-02
- **Author:** Yannick Martini
- **Lesson:** L06

## Context

Two jobs are now images ([reproduce](../reproduce.md)):

| Image | What it runs | Built from |
|---|---|---|
| `ytno-ingestion` | connector, extractor, consumer, legacy load | `ingestion/Dockerfile` |
| `ytno-dbt` | `dbt build` for silver and gold | `transform/Dockerfile` |

Lesson 7 will schedule them, so a scheduled run must name **one exact build**,
and a bad build must be undone by naming the previous one. A tag decides
both. Facts that bear on the choice:

| Fact | Value | Source |
|---|---|---|
| Image sizes | the course repository `dataeng` held 1,077 MB for all groups before our push | `gcloud artifacts repositories list`, 2026-11-02 |
| Registries offered | Docker Hub (public, free) or Artifact Registry ($0.100 / GiB-month above 0.5 GiB, private) | project brief, lesson 6 |
| A registry already exists | `europe-west1-docker.pkg.dev/data-engineering-i2/dataeng`, created by the teaching team "for the students' images" | same listing |
| What we may do there | push: yes; delete a tag: **no** (`artifactregistry.tags.delete` denied) | [reproduce](../reproduce.md), retention section |
| What is inside the images | our ingestion code, `connection.yaml` naming the bucket and the blocked columns | Dockerfiles |

## Options considered

**What goes in a tag**

| Option | For | Against |
|---|---|---|
| `latest` | Nothing to choose | Points at a different build every week: a run cannot be traced, and the reproduction is impossible by construction. Excluded by the brief |
| Semantic version (`1.4.0`) | Says what kind of change it is | Someone must decide and bump it; nothing ties it to a commit |
| Git short SHA alone (`d5b428a`) | Names exactly one commit | Says nothing about age; sorting tags tells you nothing |
| **Date + SHA (`2026-11-02-d5b428a`)** | Names one commit **and** sorts by age, which the retention rule needs | Two builds the same day from the same commit get the same tag (they are the same code, so that is correct) |

**Which registry**

| Option | For | Against |
|---|---|---|
| Docker Hub | Free, our own account, we can delete | **Public**: anyone could pull our code and configuration; one more account and token per member |
| **Artifact Registry, the course's `dataeng`** | Private, in our project and region, nothing to create; pulls with the gcloud login we already use; the teacher can read it | Shared with other groups (we prefix `ytno-`); we cannot delete, so retention depends on the owner |
| Our own Artifact Registry repository | Private and fully ours | Needs `artifactregistry.repositories.create`, which the course project does not give us; costs above 0.5 GiB |

## Decision

- **Tag:** `<UTC date>-<git short sha>`, e.g. `2026-11-02-d5b428a`, produced
  by `scripts/release_images.sh`, which **refuses to build from uncommitted
  changes**, so every tag names a commit someone can check out. **No image is
  ever tagged `latest`.**
- **Registry:** `europe-west1-docker.pkg.dev/data-engineering-i2/dataeng`,
  images named `ytno-ingestion` and `ytno-dbt`.
- **Pinned at both ends** in both Dockerfiles: `python:3.12.12-slim-bookworm`
  and every dependency with `==`. Both images run as a non-root user (uid
  10001) and contain no credential (`.dockerignore`).

## Rollback, as commands

A scheduled job runs a tag written in `scripts/images-in-use.txt` (lesson 7).
To roll back after a bad release:

```bash
REG=europe-west1-docker.pkg.dev/data-engineering-i2/dataeng
gcloud artifacts docker tags list $REG/ytno-dbt          # 1. find the previous tag
docker pull $REG/ytno-dbt:2026-11-02-d5b428a             # 2. check it is still there
docker run --rm -v "$APPDATA/gcloud:/home/app/.config/gcloud:ro" \
  $REG/ytno-dbt:2026-11-02-d5b428a build                 # 3. run it by hand once
# 4. put that tag back in scripts/images-in-use.txt and in the DAG, commit, merge
```

Nothing is rebuilt to roll back: the previous image is pulled by its tag, and
its digest proves it is the build that ran before.

## Retention policy

- **Keep:** the 3 newest dated tags of each image, plus any tag listed in
  `scripts/images-in-use.txt` (what a schedule runs), whatever its age.
- **Delete:** every other tag, including tags outside the scheme.
- **Never delete "untagged" versions ourselves**: in a multi-platform build
  they are the parts of tagged images (see below).
- **Executed** with `scripts/prune_images.sh` (dry run first, then
  `--apply`), after each release.

**Evidence** ([reproduce](../reproduce.md), retention section): run on
2026-11-02 against a deliberately pushed `retention-test` tag. The script
selected the right tag; the deletion was **refused** by IAM, so the tag is
still there. Retention on `dataeng` can only be applied by its owner; we have
asked the teaching team. Until then, the policy is enforced at the source:
the release script only pushes dated tags, two per release.

The dry run also caught our own bug: the first script version would have
deleted four "untagged" versions that were the platform manifests and build
attestations inside our two tagged images, breaking both.

## Consequences

- **Easier:** any run can be traced to a commit; rollback is a pull, not a
  rebuild; the reproduction proved the image gives byte-identical output.
- **Harder:** every release must be committed first; we depend on the teaching
  team for deletions; storage grows by about two images per release until the
  owner prunes.
- **What we watch:** our share of `dataeng` (`gcloud artifacts docker images
  list … --include-tags`), and that no tag outside the scheme appears.

## What would change our mind

- **The images had to be pulled by machines outside the project** (a
  partner, a public CI): Docker Hub, with the code reviewed for anything that
  must not be public.
- **Retention stays impossible** on `dataeng` and our images grow past
  0.5 GiB: ask for our own repository with a cleanup policy, or for
  `artifactregistry.repoAdmin` on our two packages.
- **Two releases a day from different commits** become common: add the time
  (`2026-11-02T0912-d5b428a`) so the tag still sorts.
