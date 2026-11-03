# Costs

What the platform costs per month, from published prices. Extended every
lesson; the input to the FinOps work of lesson 9.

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

## Change log

| Lesson | What was added |
|---|---|
| L02 | Prices, bronze bucket storage and operations, ×100 scenario |
| L02 | Storage prices confirmed for `europe-west1` on the pricing page (2026-11-03) |
