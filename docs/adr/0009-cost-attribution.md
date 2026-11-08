# ADR-0009: Attribute spend with labels on resources and on query jobs

- **Status:** accepted
- **Date:** 2026-11-08
- **Author:** Yannick Martini
- **Lesson:** L09

## Context

Somebody asks what the pipeline costs. Until this lesson the honest answer was
a shrug: nothing in the bill said which lines were ours. The facts that
constrain how we can answer ([costs](../costs.md), lesson 9):

| Fact | Source |
|---|---|
| `data-engineering-i2` is one project for about twenty groups, on one billing account; we cannot create projects, read the project's IAM, or reach the organisation | infra/iam.md, docs/infra.md |
| No billing view was given to our group; `INFORMATION_SCHEMA.JOBS` is what we can read | `finops/measure.py` §7 |
| Our largest cost is BigQuery analysis: 25.0 GiB billed in a week, against 0.7 GiB stored in total | costs.md §3 |
| BigQuery bills analysis per **job**: a label on a dataset reaches the storage line, never the query lines | lesson 9, costs.md §1 |
| 2,021 jobs before 2026-11-08 carried no label: attributable to a person for 180 days, to a pipeline never | `finops/measure.py` §3 |
| Labels apply from the moment they are set, never backwards | lesson 9 |

## Options considered

| Option | Buys us | Costs us |
|---|---|---|
| **Labels on every resource and every job (ours)** | One project, one bill, attribution by a `GROUP BY` on the label; set once in Terraform (`default_labels`) and once in dbt (`query-comment`) | Forward only; nothing enforces them; a job run by hand or by a tool we did not configure is blank |
| A project per team | Attribution for free, by `project.id`, and a hard boundary for access too | A project to provision per team, which we are not allowed to do; cross-team data becomes cross-project grants |
| Tags instead of labels | Inherited by everything under a folder, and can be **required** by an organisation policy | Organisation-level setup we do not have; and tags do not reach a query job, only resources |
| Split the bill by hand | Nothing to set up | Somebody's afternoon every month, and always wrong: our 2,021 unlabelled jobs could only be split by person, not by pipeline |

## Decision

- **Four keys** (`team`, `environment`, `pipeline`, `layer`), defined and
  justified in [costs.md §1](../costs.md#1-the-label-convention).
- **Resources:** `team`, `environment` and `pipeline` once, as Terraform's
  `default_labels`, so a resource added later is labelled without anyone
  remembering; `layer` on each resource. The state bucket, which Terraform
  cannot manage, by its script.
- **Jobs:** every dbt query carries the four keys, plus `invocation_id` and
  `node_id`, through dbt's query comment (`job-label: true`). This is where our
  money is, so it is the label that matters most.
- **The fallback stays:** `user_email` in `INFORMATION_SCHEMA.JOBS` for anything
  unlabelled, for as long as BigQuery keeps it (180 days).

## Consequences

- "What does the pipeline cost?" is now a query: jobs with
  `pipeline = ytno-daily`, grouped by `layer` or by `invocation_id`.
  `finops/dbt_runs.py` does it; it is how the saving in costs.md §4 was
  measured, run by run, instead of guessing runs from timestamps.
- **The scheduled pipeline is not labelled yet.** Its dbt image predates this
  change; until a new `ytno-dbt` image is released and the DAG points at it,
  scheduled jobs are blank. Same for `load_warehouse`'s `bq` commands (loads
  are free; the row counts are not).
- Everything before 2026-11-08 stays unattributable by label, and we say so.
- Labels cost nothing and change no behaviour: the Terraform plan is in-place
  updates only, 0 to add, 0 to destroy.

## With ten teams

Not more labels. Labels rot because nothing refuses a resource without them;
with ten teams, somebody's will be missing by the second month.

- **A project per team** for what each team owns, with the shared layers
  (bronze, the warehouse) in a platform project: attribution by `project.id`
  needs no discipline, and the project is also the access boundary lesson 10
  needs.
- **Tags, required by an organisation policy**, for the keys that must never be
  missing (`team`, `environment`): a resource without them is refused at
  creation, not discovered on the bill.
- **Labels kept for what a project cannot express:** `pipeline` and `layer`
  inside a project, and every job label, because neither projects nor tags
  reach a query job.
- **A billing view per team**, filtered on its projects, so each team reads its
  own spend without reading anyone else's.

## What would change our mind

- If BigQuery offered tags on jobs, or an organisation policy that refused an
  unlabelled job, we would enforce `team` instead of relying on dbt's
  configuration.
- If the cohort's shared free tier ran out, money would become a real unit and
  we would need the billing export itself, not only `JOBS`: we would ask the
  teaching team for a view filtered on our labels.
