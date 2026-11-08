# ADR-0010: Decide access by the class of a column, not by table, view or trust

- **Status:** accepted
- **Date:** 2026-11-08
- **Author:** Yannick Martini
- **Lesson:** L10

## Context

Lesson 9 told us whose each cost is. This decides who may read each piece of
data, and why that decision is made per **class of column**. The facts
([governance](../governance.md)):

| Fact | Source |
|---|---|
| 173 columns in 30 tables and views; 5 are directly or indirectly identifying (`phone`, `street_address`, `zip`, `city`, `state`), 22 pseudonymous, 7 free text nobody has read | governance.md §1 |
| All of the identifying columns sit in one warehouse table, `shipping_details`, which the pipeline reloads with `--replace` every day | inventory, DAG |
| In 180 days, no job read those 5 columns: dbt only takes `address_id` and the country | `who_reads.py` |
| Gold already holds no personal class: lesson 5 kept persons out by design | governance.md §1 |
| Until lesson 10 every student of the cohort could read the 5 columns (BigQuery's default `projectReaders` on our datasets) | inventory §2 |
| Every student also holds, through the project, fine-grained read on every policy tag and the right to delete any taxonomy | `policy_tags.py diagnose` |
| Four consumers are described: engineers, the pipeline, the ML team, analysts | access matrix |

## Options considered

| Option | Buys you | Costs you |
|---|---|---|
| **Classify columns, grant on the class (ours)** | One rule that follows the data: a new table with a `phone` column is protected by tagging it, without a new grant or a new view. Auditable: the class is on the column, and a refusal names the tag | Two grants to reason about (dataset access, then the tag); a tag silently protects nothing if misconfigured, and we hit both ways it fails: a reload that drops it, and a project role that bypasses it |
| A view per consumer | Exactly the right shape for each one, no tagging, works on any BigQuery setup | A view to write and maintain per consumer, forever; the base table stays readable by anyone with dataset access, so the views are a convenience, not a control |
| A dataset per sensitivity level | Simple, coarse, hard to get wrong; dataset access is the one control we proved works | The same rows copied twice (personal and not), two pipelines to keep in step; our personal columns sit in one table that we would have to split |
| Trust people not to query it | Nothing to build | Not a control. Before this lesson it was our control, and `who_reads.py` could only show that nobody had looked yet |

## Criteria

- **Survives new tables:** the next source with a phone number should be
  protected by classifying a column, not by redesigning access.
- **Says why on refusal:** a refusal should name what the data is, so the
  person knows what to request.
- **Smallest copy of personal data:** no second copy of the rows.
- **Verifiable:** we must be able to check that it holds, not only that it is
  configured.

## Decision

- Every column carries a class (public, internal, pii.pseudonymous,
  pii.location, pii.contact, unclassified) and an owner, in
  [governance.md](../governance.md).
- The two directly or indirectly identifying classes are **policy tags**
  (`pii-contact`, `pii-location`, taxonomy `ytno-data-classes`, declared in
  Terraform), applied to the columns by `governance/policy_tags.py` and
  **re-applied by the pipeline after every reload**, which fails loudly if a
  tag did not come back.
- Nobody is granted fine-grained read: no job needs it. An exception is a
  reviewed pull request granting one person one tag until a date.
- **Dataset access stays the outer wall**: owners, the dataset owner and the
  members, nothing else (`projectReaders` and `projectWriters` removed).
- **Gold stays free of personal classes**, so the ML team and analysts need no
  tag at all: the consumers outside the group read a layer with nothing to
  protect.

We keep the dataset-per-level idea in one place: personal data never reaches
gold, which is a dataset boundary in effect.

## Consequences

- A new personal column is protected by one line in `CLASSIFIED`
  (`policy_tags.py`) and a pull request. No new view, no new grant.
- The protection depends on two things we found broken in one evening, so we
  check them rather than trust them: `load_warehouse` re-applies the tags and
  fails if they are missing, and `policy_tags.py verify` reads the columns.
- **In this lab it refuses nobody.** Every student inherits fine-grained read
  from a project role, so verification by refusal was not possible with our
  accounts (governance.md, gap 1). The design is right for a project where
  roles are granted per person; on this one, dataset access is what actually
  keeps the rest of the cohort out.
- `roles/datacatalog.categoryAdmin` (and anything holding
  `taxonomies.delete`) is a privileged role: deleting the taxonomy unprotects
  every column while the schemas still look classified.

## With more teams

The answer changes with scale, and the direction is clear. With ten teams the
classes stay and the tags stay, but **access goes to groups, not people**
(`pii-readers@`, one binding per tag), the taxonomy is owned by a separate
admin project so no data team can delete it, and a scheduled check reads each
tagged column with an account that must be refused, because the only proof a
column is protected is a refusal.

## What would change our mind

- If the project role that bypasses the tags cannot be removed for students,
  a **dataset per level** becomes the stronger option here: dataset access is
  the control we proved works. We would move `shipping_details`' personal
  columns into a `ytno_restricted` dataset readable by the ingestion owner
  only.
- If one consumer needed a shape no other consumer needs, a view for that one
  consumer, on top of the tags, not instead of them.
