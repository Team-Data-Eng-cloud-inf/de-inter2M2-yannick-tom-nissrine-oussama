# Data flows

One row per flow: where the data comes from, what it is, who uses it, how often
it moves, and in which format.

Sources are taken from the company repository
([albert-marketplace](https://github.com/TangoAI-AlbertSchool-Data-Eng-Cloud/albert-marketplace),
v1.0.0): a PostgreSQL 17 operational database written by the storefront, a Kafka
topic fed by the storefront traffic, and a one-off CSV export of the legacy
extract.

## Source flows (operational, already exist)

| # | Source | Data | Consumer | Frequency | Format | Notes |
|---|---|---|---|---|---|---|
| 1 | Storefront API (FastAPI) | Orders, order lines, payments, shipments, stock decrements, new customers | PostgreSQL `marketplace` (operational DB) | Continuous, one transaction per checkout | SQL inserts/updates | The system that serves customers. ~200 orders per simulated day, clock accelerated ×15 |
| 2 | Storefront warehouse endpoint | Shipment status changes (`processing` → `in_transit` → `delivered`), restocking | PostgreSQL `shipment`, `product.qty` | Every simulated hour | SQL updates | Rows are **updated in place**: a batch extract only sees the latest status |
| 3 | Load generator / storefront sessions | Clickstream events: `product_viewed`, `added_to_cart`, `order_placed`, with `session_id`, `buyer_id`, `event_time`, `emitted_at`, `schema_version` | Kafka topic `clickstream` (3 partitions) | Continuous stream | JSON messages, keyed by `buyer_id` | Not stored in PostgreSQL: if we do not consume it, it is lost |
| 4 | Legacy extract | 27 tables (orders, order lines, customers, addresses, cards, products, reviews…) | Data platform (first bronze load) | One-off | CSV, `legacy_csv.tar.gz` (~75 MB) | Pandas index column `Unnamed: 0`, phones lose their leading zero if read with defaults |

## Platform flows (what the platform has to deliver)

| # | Source | Data | Consumer | Frequency | Format | Notes |
|---|---|---|---|---|---|---|
| 5 | `orders`, `order_items`, `customer_shipping`, `shipping_details`, `product` | Units sold per product, per country, per day | ML team (demand forecasting) | Daily | Gold table in the warehouse | The request in the brief. Every order exists twice in the source: must be deduplicated first |
| 6 | `orders`, `payment` | Revenue per day, per country, per payment method | Finance | Daily, monthly close | Gold table / dashboard | €39.2M in `payment` over three years. Duplicate orders double it if not removed |
| 7 | `shipment`, `carrier` | Delivery delays and status per carrier | Operations / logistics | Daily | Gold table / dashboard | Needs status history, which the source overwrites (see flow 2) |
| 8 | `clickstream` topic | Funnel: views → cart → order, conversion per product | Marketing / product | Daily (hourly at most) | Gold table | Late events: partition by `event_time` or `emitted_at` is a decision for lesson 3 |
| 9 | `review`, `product_reviews`, `product` | Ratings and review counts per product | Catalogue / merchandising, ML features | Daily | Gold table | Free text: 14 empty reviews, may contain personal data |
| 10 | `customer`, `shipping_details` | Customer contact details and addresses | Customer service | On demand | Read from the operational DB / storefront | Personal data. Not an analytics flow: stays out of gold |
| 11 | `customer.pwd`, `payment_details.card_no`, `payment_details.cvv` | Passwords and card numbers | **Nobody** | Never | — | Must be excluded at the connector, before bronze |

## Under the matrix, answer

### Which flows carry personal data?

- **Flows 1, 4, 10 and 11** carry direct identifiers: names, emails and phones in
  `customer`, street addresses and phones in `shipping_details`, and the worst
  case, plaintext passwords (`customer.pwd`) and card numbers with their CVV
  (`payment_details`). Flow 11 exists only to say these never leave the source.
- **Flows 3 and 8** (clickstream) carry `buyer_id` and `session_id`. They are
  pseudonymous, not anonymous: joined with `customer`, they identify a person,
  so under GDPR they are personal data.
- **Flows 5, 6 and 9** carry `buyer_id` through `orders` and `review`, and
  flow 9 carries free text that may contain anything.
- Flows 5 and 6 only need the **country** of the buyer, not the address: the
  platform should carry `country` and drop the street, phone and name before
  gold.

### Which consumers read directly from a system that also serves customers?

- **Customer service (flow 10)** reads the operational PostgreSQL, which the
  storefront writes to on every checkout.
- **Today, every analytical need (flows 5 to 9) would have to query that same
  database**, because there is no other copy. A heavy analytical query there
  competes with checkouts. The target is that no analytical consumer reads the
  operational DB: ingestion reads it once (incrementally or through CDC, since
  `wal_level=logical` is enabled), and consumers read the warehouse.

### Where could the same figure be computed twice, in two different ways?

- **Revenue**: from `payment.amount` (flow 6) or from the sum of
  `order_items.qty × price_at_purchase`. They should agree, but only if both
  sides remove the duplicated orders the same way, and the five products priced
  below half a cent round to €0.00 on the order line.
- **Units sold**: from `order_items` (flow 5), from `shipment` (one row per
  order line, flow 7), or from `order_placed` events in the clickstream (flow
  8). Three sources, three possible numbers.
- **Country of an order**: from the buyer's default shipping address or from the
  billing address in `payment_details`. A buyer can have up to three addresses,
  so a careless join multiplies rows.
- **Orders per day**: with or without the duplicate orders, which are dated 0 to
  4 days after the original: the duplicates also move volume to other days.