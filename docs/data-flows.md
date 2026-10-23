# Data flows

One row per flow: where the data comes from, what it is, who uses it, how often
it moves, and in which format.

Built from the brief (lesson 1, exercise 1) and from the company repository
([albert-marketplace](https://github.com/TangoAI-AlbertSchool-Data-Eng-Cloud/albert-marketplace),
v1.0.0): a PostgreSQL 17 database written by the web shop, a Kafka topic fed by
shop sessions, and a one-off CSV export of the legacy extract.

## Current flows (what exists today)

| # | Source | Data | Consumer | Frequency | Format | Notes |
|---|---|---|---|---|---|---|
| 1 | Web shop (checkout) | Orders, order lines, payments, stock decrements, new customers | PostgreSQL `marketplace` | Continuous | Database writes | The database that serves customers. ~200 orders per simulated day, clock ×15 |
| 2 | Web shop (reviews) | Ratings, review titles and texts, photo links | PostgreSQL `marketplace` | Continuous | Database writes | Free text; images are URLs only, no files |
| 3 | Storefront warehouse endpoint | Shipment status (`processing` → `in_transit` → `delivered`), restocking | PostgreSQL `shipment`, `product.qty` | Every simulated hour | Database updates | Updated **in place**: the previous status is lost |
| 4 | PostgreSQL `marketplace` | Orders, customers, products | Analysts | On demand | SQL queries | Analysts query the same tables checkout writes to, including those holding saved cards and passwords |
| 5 | PostgreSQL `marketplace` | Selected tables | Analysts' spreadsheets | Nightly | CSV export | Opened by hand. The reports built on flows 4 and 5 disagree on revenue |
| 6 | Web shop sessions | Clickstream events: `product_viewed`, `added_to_cart`, `order_placed`, with `session_id`, `buyer_id`, `event_time`, `emitted_at`, `schema_version` | Kafka topic `clickstream` (3 partitions) | Continuous stream | JSON messages, keyed by `buyer_id` | Stored nowhere today: what is not consumed is lost |
| 7 | (Wanted) daily demand | Units sold per product, per country, per day | ML team | Daily | Does not exist yet | The request in the brief |

## Target flows (what the platform will deliver)

| # | Source | Data | Consumer | Frequency | Format | Notes |
|---|---|---|---|---|---|---|
| 8 | Legacy extract | 27 tables (orders, order lines, customers, addresses, cards, products, reviews…) | Data platform (first bronze load) | One-off | CSV, `legacy_csv.tar.gz` (~75 MB) | Pandas index column `Unnamed: 0`; phones lose their leading zero if read with defaults |
| 9 | `orders`, `order_items`, `customer_shipping`, `shipping_details`, `product` | Units sold per product, per country, per day | ML team (demand forecasting) | Daily | Gold table in the warehouse | Replaces flow 7. Every order exists twice in the source: must be deduplicated first |
| 10 | `orders`, `payment` | Revenue per day, per country, per payment method | Analysts, finance | Daily | Gold table | Replaces flows 4 and 5 for revenue: one definition instead of one per report. €39.2M in `payment` over three years, doubled if duplicates are kept |
| 11 | `shipment`, `carrier` | Delivery delays and status per carrier | Analysts, operations | Daily | Gold table | Needs status history, which the source overwrites (flow 3) |
| 12 | `clickstream` topic | Funnel: views → cart → order, conversion per product | Analysts, marketing | Daily | Gold table | Late events: partitioning by `event_time` or `emitted_at` is a lesson 3 decision |
| 13 | `review`, `product_reviews`, `product` | Ratings and review counts per product | Analysts, ML features | Daily | Gold table | Free text: 14 empty reviews, may contain personal data |
| 14 | `customer.pwd`, `payment_details.card_no`, `payment_details.cvv` | Passwords and card numbers | **Nobody** | Never | — | Excluded at the connector, before bronze |

## Under the matrix, answer

### Which flows carry personal data?

- **Flows 1, 4, 5 and 8** carry direct identifiers: names, emails and phones in
  `customer`, street addresses and phones in `shipping_details`, and the worst
  case, plaintext passwords (`customer.pwd`) and card numbers with their CVV
  (`payment_details`). Flow 14 exists only to say these never leave the source.
- **Flows 6 and 12** (clickstream) carry `buyer_id` and `session_id`. They are
  pseudonymous, not anonymous: joined with `customer`, they identify a person,
  so under GDPR they are personal data.
- **Flows 2 and 13** carry `buyer_id` on each review and free text that may
  contain anything.
- **Flows 9 and 10** only need the buyer's **country**, not their address: the
  platform carries `country` and drops street, phone and name before gold.

### Which consumers read directly from a system that also serves customers?

- **The analysts (flow 4)** query the operational PostgreSQL on demand: their
  reports scan the tables checkout writes to, so a heavy report competes with
  customers' orders, and the analysts can read the tables that hold saved cards
  and passwords.
- **The nightly CSV export (flow 5)** reads the same database every night.
- The target: ingestion reads the database once (incrementally, or through CDC
  since `wal_level=logical` is on), and every analytical consumer reads the
  warehouse.

### Where could the same figure be computed twice, in two different ways?

- **This is already happening:** the brief says the reports disagree on
  revenue. Each report handles the duplicated orders its own way.
- **Revenue**: from `payment.amount` or from the sum of
  `order_items.qty × price_at_purchase`. They agree only if both remove the
  duplicated orders the same way; five products priced below half a cent round
  to €0.00 on the order line.
- **Units sold**: from `order_items` (flow 9), from `shipment` (one row per
  order line, flow 11), or from `order_placed` events (flow 12). Three sources,
  three possible numbers.
- **Country of an order**: from the buyer's default shipping address or from
  the billing address in `payment_details`. A buyer has up to three addresses,
  so a careless join multiplies rows.
- **Orders per day**: with or without the duplicates, which are dated 0 to 4
  days after the original, so they also move volume to other days.