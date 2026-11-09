# Architecture decision records

An ADR records **one** decision: the context, the options, the choice and its
consequences. It fits on one page.

- **An ADR is never rewritten.** A later decision that changes it gets a new ADR
  that supersedes it, and the old one's status says so.
- **Number them in order:** `0001-target-architecture.md`,
  `0002-...`.
- **Start from** [`0000-template.md`](0000-template.md).
- **Every group member writes at least one ADR** during the course.

The format follows Michael Nygard's "Documenting Architecture Decisions" (2011),
with two sections added for this course: the options considered and the
criteria.

## Who defends which decision

Every decision record is claimed by one named member, who answers for it at
the oral defence. The author wrote it; the defender owns it on the day.

| ADR | Decision | Author | Defends it |
|---|---|---|---|
| [0001](0001-target-architecture.md) | Two-tier: Cloud Storage lake, BigQuery warehouse | Yannick Martini | Yannick Martini |
| [0002](0002-bronze-layout.md) | Bronze as Snappy Parquet, month partitions for orders | Yannick Martini | Yannick Martini |
| [0003](0003-ingestion-modes.md) | Incremental on identity keys, full refresh for products, at-least-once consumer | Yannick Martini | Yannick Martini |
| [0004](0004-warehouse-pricing.md) | BigQuery on demand, capped at 1 GiB per query | Yannick Martini | Yannick Martini |
| [0005](0005-materialisations.md) | Silver as views, gold as tables | Yannick Martini | Yannick Martini |
| [0006](0006-image-tags.md) | Images tagged `<date>-<sha>`, 3 newest kept | Yannick Martini | Yannick Martini |
| [0007](0007-idempotency.md) | Reruns are safe: positions saved after the write, warehouse replaced from bronze | Oussama Oubenal | Oussama Oubenal |
| [0008](0008-remote-state.md) | Terraform state in a versioned Cloud Storage bucket | Tom Bouillaguet | Tom Bouillaguet |
| [0009](0009-cost-attribution.md) | Spend attributed with labels on resources and on query jobs | Yannick Martini | Nissrine Ifegh |
| [0010](0010-data-classification.md) | Access decided by the class of a column | Yannick Martini | Yannick Martini |
