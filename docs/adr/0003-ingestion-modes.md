# ADR-0003: Append-only incremental reads on identity keys for the database, full refresh for products, an at-least-once consumer for the clickstream

- **Status:** accepted
- **Date:** 2026-11-01
- **Author:** Yannick Martini
- **Lesson:** L03

## Context

Bronze ([ADR-0002](0002-bronze-layout.md)) was filled once, by hand, from a CSV
export. From now on it must fill itself from the company's live systems:

- **PostgreSQL** `marketplace`: the storefront writes orders, order lines and
  payments continuously, and changes rows in place (stock in `product.qty`,
  shipment status).
- **Kafka** topic `clickstream`: 3 partitions, events kept 168 h or 256 MB,
  stored nowhere else.

Constraints:

| Constraint | Fact | Source |
|---|---|---|
| Tools | **Route 3**: no Airbyte on our machines; Python, a PostgreSQL driver and gcloud | teaching team's route assignment; exercise 1 |
| Streams the next lessons need | `orders`, `order_items`, `review`, `product_reviews`, `product`, `customer_shipping`, `shipping_details` | project brief, lesson 3 |
| Columns that must never arrive | `customer.pwd`, `payment_details.card_no`, `payment_details.cvv` | project brief, lesson 3 |
| Change patterns | `orders`, `order_items`, reviews and addresses are written once; `product` is updated in place (stock, restocking every simulated hour) | company repository, `generators/live/traffic.py` |
| Freshness needed | Daily for every consumer | [data flows](../data-flows.md) |

## Options considered

| Source | Option | For | Against |
|---|---|---|---|
| Append-mostly tables | **Incremental on an identity key** (`order_id`, `review_id`, `address_id`) | Simple; unique and only growing, so `>` neither re-reads nor skips same-value rows; one query per run | Never sees UPDATEs or DELETEs; can miss a row committed out of id order |
| | Incremental on a date (`order_date`) | A business meaning | Exercise 1: with `>`, an order inserted later with the cursor's date is lost for good; with `>=`, the boundary rows come back every run |
| | CDC (logical replication slot) | Sees INSERT, UPDATE and DELETE | Not available on route 3 without writing a WAL decoder; a slot nobody reads makes the database keep WAL for ever (exercise 1: 9,776 bytes retained within seconds) |
| `product` | **Full refresh** | Sees every price and stock change; no state | Copies 42,858 rows at every run |
| | Incremental on `p_id` | Small runs | `p_id` is not ordered and never changes: an update to price or stock is invisible |
| `clickstream` | **Consumer, commit after write** | Nothing lost if it crashes; simple | A crash between write and commit duplicates a batch |
| | Commit before write | No duplicates | A crash after the commit loses the batch for good |
| Connector (route 3) | **A connection declared in `connection.yaml`, run by our code** | Every stream, mode, cursor and blocked column in one reviewed file; checked at start-up | We maintain the code that Airbyte would have maintained: retries, state, schema discovery |

**Libraries:** psycopg 3 (plain SQL, no ORM), confluent-kafka, jsonschema,
google-cloud-storage, pyarrow. Pinned in `ingestion/requirements.txt`.

## Evidence

All numbers are our own: lesson 3's exercise 1 (route 3, 2026-10-27) and the
group runs of 2026-11-01.

| Measure | Value | What it shows |
|---|---|---|
| Rows after an UPDATE that did not move the cursor (exercise 1) | **0** | Incremental reads miss updates: unacceptable for `product`, acceptable for write-once tables |
| What CDC saw that a cursor did not (exercise 1) | INSERT, UPDATE to 24.50, DELETE | The price of not using CDC: updates and deletes |
| Connector, first run | 223,484 orders, 410,081 lines, 111,322 reviews, 200,001 addresses, 42,858 products | Full history on the first run, no secret column (`blocked_columns_found: []`) |
| Connector, second run 2.5 min later | 9 orders, 27 lines, 0 elsewhere, 42,858 products again | Incremental works; full refresh repeats the whole table |
| Cursors after the first run | `orders` 223530, `order_items` 223531 | An order committed between two reads: out-of-order commits are real |
| Consumer killed after writing 50 events, before the commit | **50** events at the same Kafka position twice | At least once, exactly as the docstring states; the duplicate equals the uncommitted batch (exercise 1: 200 for a batch of 200) |
| Broken events sent on purpose | 3 in the DLQ with their reasons; 940 good events in the same batch | Rejected, not dropped; the flow did not stop |
| `event_id`s found at two Kafka positions | **396** | The producer re-issues ids after a restart (seeded generator): `event_id` alone is not a key |

## Decision

| Source | Mode | Cursor / commit | Partition (ADR-0002) | Guarantee | Silver deduplicates on |
|---|---|---|---|---|---|
| `orders` | incremental | `order_id >` | `order_month` | at least once; no updates, no deletes | `order_id` |
| `order_items` | incremental | `order_id >` | `order_month` | same | (`order_id`, `p_id`) |
| `review`, `product_reviews` | incremental | `review_id >` | `ingest_date` | same | `review_id` (+ `p_id`) |
| `customer_shipping`, `shipping_details` | incremental | `address_id >` | `ingest_date` | same; address changes missed | (`address_id`, `c_id`) / `address_id` |
| `product` | full refresh | none | `ingest_date` | complete snapshot per run | latest `_extracted_at` per `p_id` |
| `clickstream` | streaming | offsets committed after the write | `event_date` from `event_time` | at least once | (`event_id`, `emitted_at`) |

Partitioning the clickstream on **`event_time`, not `emitted_at`**: `event_time`
is the shop's clock, the same clock as `orders.order_date`, so a day of clicks
joins a day of orders. `emitted_at` is the producer's wall clock. The cost: a
late event lands in an old partition, so a daily job must re-read recent days
(lesson 7).

The secret columns are blocked in the connector, at the source, for every
stream: `connection.yaml` declares them, the code refuses to start if the two
disagree, and no query uses `SELECT *`.

## Consequences

**Easier**

- Every path can be re-run after a failure without losing data: positions are
  saved only after bronze has the data.
- One file, `connection.yaml`, says what is read, how and what is never read.

**Harder**

- Silver must deduplicate every source, with a different key per source, and
  must not trust `event_id` alone.
- Updates and deletes are invisible except for `product`. Shipment status and
  customer erasure cannot be built on these streams.
- `product` grows bronze by a full copy per run.
- The cursors live in `ingestion/state/` on one laptop: losing that folder
  re-lands the whole history.

**What would change our mind**

- **A need for updates or deletes** (shipment status history, erasure proof):
  move those tables to CDC, and add the slot to the failure-mode list with its
  drop command.
- **Runs more frequent than daily**: product copies multiply (24 a day if
  hourly); switch `product` to CDC or to a changed-rows query once the table
  has an `updated_at`.
- **A row lost to an out-of-order commit** (a gap in `order_id` that later
  fills in the source): re-read a safety window (`order_id > cursor - N`) and
  rely on silver's deduplication.
- **The producer fixed** to issue unique ids: deduplicate on `event_id` alone.
