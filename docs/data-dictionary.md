# Data dictionary

Every table landed in bronze, and for each column its type, its meaning, and
whether it carries personal data.

- **Version:** v2, lesson 3. v1 (lesson 2) covered the legacy CSV export
  (`legacy_csv.tar.gz`, company dataset v1.0.0), landed on 2026-11-01 by
  [`ingestion/legacy_to_bronze.py`](../ingestion/legacy_to_bronze.py). v2 adds
  the live paths: PostgreSQL through the connector, and the clickstream
  (sections at the end).
- **Where:** `gs://data-engineering-i2-ytno-bronze/bronze/legacy_csv/<table>/`.
  Layout and partition keys: [ADR-0002](adr/0002-bronze-layout.md).
- **Source type** is the type in the company's PostgreSQL schema
  (`db/migrations/` in the company repository). **In bronze every column is
  `STRING`**: values are kept exactly as exported, and typing happens in silver
  (lesson 5).

## How to read the "Personal data" column

| Mark | Meaning | What it means for the platform |
|---|---|---|
| **SECRET** | Password or payment card data | **Never ingested.** Excluded by the loading script; must also be excluded by every connector (lesson 3) |
| **Direct** | Identifies a person on its own: name, email, phone, street address | Lands in bronze; must not reach gold; restricted and audited (lesson 10) |
| **Pseudonymous** | An identifier that points to a person once joined with `customer` | Personal data under GDPR; keep only where a join needs it |
| **Free text** | Written by a person, may contain anything | Treated as personal until proven otherwise |
| **Indirect** | Not identifying alone, identifying in combination (postcode, town) | Coarsen before gold (country, not postcode) |
| no | No personal content | |

## Common to the export

| Column | Tables | Meaning | Personal data |
|---|---|---|---|
| `Unnamed: 0` | every table except `order_items` and `payment` | The pandas index written into the CSV by the original export, 0 to n-1. Meaningless; kept because bronze drops nothing, removed in silver | no |
| partition column (`order_month`, `created_month`, `ingest_date`) | all | Not in the CSV: lives in the object path, added by the loading script. See ADR-0002 | no |

## Customers and accounts

### `customer` — 130,766 rows: everyone with an account, buyers and sellers

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `c_id` | VARCHAR(40) | Customer key. For buyers, the pseudonymous Amazon user id from the source dataset | **Pseudonymous** |
| `fname` | VARCHAR(200) | First name; for sellers, the company name. Contains the strings `NA`, `None`, `N/A`, `NULL` as values | **Direct** |
| `lname` | VARCHAR(30) | Last name; `company` for sellers | **Direct** |
| `phone` | CHAR(10), now VARCHAR(15) | Mobile number in the country's format, **text with a leading zero**: read as a number, it loses that zero | **Direct** |
| `email` | VARCHAR(250) | Email address (fake domains) | **Direct** |
| ~~`pwd`~~ | VARCHAR(60) | **Plaintext password.** Not in bronze | **SECRET — excluded** |

### `buyer` — 100,000 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `buyer_id` | VARCHAR(40) | A customer who buys; equals `customer.c_id` | **Pseudonymous** |

### `seller` — 30,766 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `seller_id` | VARCHAR(40) | A customer who sells; equals `customer.c_id` | **Pseudonymous** |
| `seller_type` | VARCHAR(200) | Kind of seller | no |
| `seller_name` | VARCHAR(1000) | Seller's trading name | no (a business), but can be a person's name for sole traders: check in lesson 10 |

### `subscription` — 50,091 rows: prime-like subscriptions

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `subscription_id` | INTEGER | Subscription key | no |
| `c_id` | VARCHAR(40) | Subscriber | **Pseudonymous** |
| `start_date`, `end_date` | DATE | Subscription period | no |

## Addresses and payment means

### `shipping_details` — 200,001 rows: delivery addresses in six EU countries

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `address_id` | INTEGER | Address key | no |
| `street_address` | VARCHAR(100) | Street and number | **Direct** |
| `city` | VARCHAR(100) | Town (real GeoNames place) | **Indirect** |
| `state` | VARCHAR(100) | Region | **Indirect** |
| `zip` | VARCHAR(10) | Postcode, text (Dutch ones end in two letters) | **Indirect** |
| `country` | VARCHAR(60) | Country: FR, DE, IT, ES, NL, BE. The only address column the daily-demand table needs | no |
| `phone` | CHAR(10) | The customer's phone, repeated on each address | **Direct** |

### `customer_shipping` — 200,001 rows: which customer owns which address

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `address_id` | INTEGER | Address | no |
| `c_id` | VARCHAR(40) | Owner | **Pseudonymous** |
| `is_default` | CHAR(1) | `'1'` for the default address. A buyer has 1 to 3 addresses: joins must filter on it, or rows multiply | no |

### `payment_details` — 100,000 rows: saved payment cards

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `payment_id` | INTEGER | Saved card key | no |
| ~~`card_no`~~ | BIGINT | **Card number.** Not in bronze | **SECRET — excluded** |
| ~~`cvv`~~ | SMALLINT | **Card security code**, some with lost leading zeros. Not in bronze | **SECRET — excluded** |
| `expiry_date` | DATE | Card expiry | **Direct** with the card holder (part of the card data) |
| `billing_address` | VARCHAR(500) | Default shipping address glued together without separators (`Cuesta Anselma Murcia 46Culla…`) | **Direct** |

### `customer_payment` — 100,000 rows: which customer owns which card

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `payment_id` | INTEGER | Saved card | no |
| `c_id` | VARCHAR(40) | Owner | **Pseudonymous** |
| `is_default` | CHAR(1) | `'1'` for the default card | no |

## Catalogue

### `product` — 42,858 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `p_id` | VARCHAR(10) | Product key (ASIN), text: some start with zeros | no |
| `p_name` | VARCHAR(1000) | Product name. Six are empty | no |
| `p_desc` | VARCHAR(5000) | Product attributes, as a JSON string | no |
| `price` | NUMERIC | Catalogue price in €, **full floating-point precision**. Five products are below half a cent | no |
| `qty` | INTEGER | Stock on hand | no |
| `category_id` | INTEGER | Category | no |

### `category` — 2 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `category_id` | INTEGER | Category key | no |
| `name` | VARCHAR(30) | Category name | no |
| `c_desc` | VARCHAR(20) | Category description | no |

### `product_images` — 186,837 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `p_id` | VARCHAR(10) | Product | no |
| `p_image` | VARCHAR(100) | URL of an image on Amazon's hosts (no file is stored) | no |

### `seller_products` — 46,593 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `seller_id` | VARCHAR(40) | Seller | **Pseudonymous** |
| `p_id` | VARCHAR(10) | Product the seller offers | no |

### `wishlist_item` — 24,810 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `product_id` | VARCHAR(10) | Product (named `product_id` here, `p_id` everywhere else) | no |
| `buyer_id` | VARCHAR(40) | Buyer who saved it | **Pseudonymous** |

## Orders, payments and shipments

### `orders` — 222,644 rows, partitioned by `order_month`

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `order_id` | INTEGER | Order key | no |
| `buyer_id` | VARCHAR(40) | Buyer | **Pseudonymous** |
| `discount_id` | INTEGER | Discount applied; always empty in this export | no |
| `payment_id` | INTEGER | Saved card used | no (a key; the card itself is SECRET) |
| `order_date` | DATE | Order date, 2023-09-15 to 2026-09-14. **Every order exists twice**: a twin 0 to 4 days later with the same buyer, payment and lines | no |

### `order_items` — 408,560 rows, partitioned by `order_month` (taken from the order)

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `order_id` | INTEGER | Order. No `Unnamed: 0` here: the table was added after the legacy extract | no |
| `p_id` | VARCHAR(10) | Product | no |
| `qty` | INTEGER | Units bought | no |
| `price_at_purchase` | NUMERIC(10,2) | Unit price paid, rounded to cents; €0.00 for the five sub-cent products | no |

### `payment` — 222,644 rows, partitioned by `created_month`

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `transaction_id` | INTEGER | Payment key | no |
| `order_id` | INTEGER | Order paid | no |
| `payment_id` | INTEGER | Saved card used; empty for methods without a card | no |
| `amount` | NUMERIC(10,2) | Amount in €: the sum of the order's lines. €39,199,900.62 in all, duplicates included | no |
| `method` | VARCHAR(20) | Payment method (`Credit Card`, …) | no |
| `status` | VARCHAR(10) | `completed`, … | no |
| `created_at` | TIMESTAMP | When the payment was taken | no |

### `shipment` — 408,560 rows: one per order line

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `shipping_id` | INTEGER | Shipment key | no |
| `order_id` | INTEGER | Order | no |
| `p_id` | VARCHAR(10) | Product shipped | no |
| `carrier_id` | INTEGER | Carrier | no |
| `shipment_type` | CHAR(2) | `PP` or `NP` | no |
| `status` | VARCHAR(10) | `processing`, `in_transit`, `delivered`. **Overwritten in place** in the source: no history | no |
| `est_delivery_date` | DATE | Estimated delivery | no |
| `actual_delivery_date` | DATE | Actual delivery; empty until delivered | no |

### `carrier` — 4 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `carrier_id` | INTEGER | Carrier key | no |
| `carrier_name` | VARCHAR(30) | Fictional carrier name | no |

## Reviews

### `review` — 111,322 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `review_id` | INTEGER | Review key | no |
| `buyer_id` | VARCHAR(40) | Author | **Pseudonymous** |
| `r_desc` | VARCHAR(20000) | Review text. 14 are empty | **Free text** |
| `title` | VARCHAR(300) | Review title | **Free text** |
| `rating` | INT | 1 to 5 | no |
| `seller_product_flag` | CHAR(1) | `P` about a product, `S` about a seller | no |

### `product_reviews` — 111,322 rows · `seller_reviews` — 111,322 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `p_id` / `seller_id` | VARCHAR | What the review is about | no / **Pseudonymous** |
| `review_id` | INTEGER | Review | no |

### `review_images` — 119,382 rows

| Column | Source type | Meaning | Personal data |
|---|---|---|---|
| `review_id` | INTEGER | Review | no |
| `review_img` | VARCHAR(200) | URL of a photo posted by the reviewer | **Free text** (a customer's photo may show a person) |

## Empty in this export

Landed anyway, so their schema is in bronze: `cart` (`cart_id`, `buyer_id`
pseudonymous, `total_qty`, `total_price`), `cart_items` (`cart_id`, `p_id`,
`qty`), `daily_deals` (`p_id`, `deal_date`, `discount`), `discount`
(`discount_id`, `discount_name`, `d_desc`, `discount_amt`), `returns`
(`return_id`, `buyer_id` pseudonymous, `p_id`, `order_id`).

## Bronze has three shapes: which table came from which path

Whoever models silver must know where a bronze table came from, because the
paths do not write the same columns or types.

| Path (prefix in the bucket) | Written by | Tables | Types | Extra columns |
|---|---|---|---|---|
| `bronze/legacy_csv/` | `legacy_to_bronze.py`, once (L02) | all 27 | **every column `STRING`**, exactly as in the CSV | `Unnamed: 0` (pandas index) in 25 tables |
| `bronze/postgres/` | `sync_postgres.py` / `extract_orders.py` (L03, route 3) | `orders`, `order_items`, `review`, `product_reviews`, `product`, `customer_shipping`, `shipping_details` | **the database's types** (integers, dates, text); `NUMERIC` stored as exact text | `_extracted_at` |
| `bronze/clickstream/` | `consume_clickstream.py` (L03) | the event stream | see below | `_kafka_partition`, `_kafka_offset`, `_received_at` |

- **No Airbyte columns** (`_airbyte_raw_id`, `_airbyte_extracted_at`,
  `_airbyte_meta`, `_airbyte_generation_id`): we are on route 3. Our
  equivalent of `_airbyte_extracted_at` is `_extracted_at`.
- **The same table exists in two paths.** `orders` is in `legacy_csv/` (the
  export, text, with `Unnamed: 0`) and in `postgres/` (the live database,
  typed). Silver reads `postgres/` for the seven tables it carries, and
  `legacy_csv/` only for the others.
- The secret columns are absent from every path.

### `_extracted_at` (PostgreSQL path)

| Column | Type | Meaning | Personal data |
|---|---|---|---|
| `_extracted_at` | STRING (ISO 8601, UTC) | When the run that read this row started. Same value for every row of a run. Use the latest per key for `product` snapshots | no |

## Clickstream — Kafka topic `clickstream`, partitioned by `event_date`

Schema: [`ingestion/clickstream.schema.json`](../ingestion/clickstream.schema.json)
(version 1). Three event types: `product_viewed`, `added_to_cart`,
`order_placed`. Fields that do not apply to a type are null.

| Column | Type | Present for | Meaning | Personal data |
|---|---|---|---|---|
| `schema_version` | INT64 | all | Version of the event format; only `1` is accepted | no |
| `event_id` | STRING (UUID) | all | Event identifier. **Not unique**: the producer re-issues the same ids after each restart (396 collisions measured on 2026-11-01). Deduplicate on (`event_id`, `emitted_at`) | no |
| `event_type` | STRING | all | `product_viewed`, `added_to_cart` or `order_placed` | no |
| `event_time` | STRING (ISO 8601, UTC) | all | When it happened, on the shop's **simulated** clock (runs 15× real time). Source of the `event_date` partition | no |
| `emitted_at` | STRING (ISO 8601, UTC) | all | When the producer sent it, **real** time | no |
| `session_id` | STRING (UUID) | all | One shopping session | **Pseudonymous**: links all of a visitor's events together |
| `buyer_id` | STRING | all | `customer.c_id` of the shopper | **Pseudonymous**: joined with `customer`, it identifies a person |
| `p_id` | STRING | viewed, added | Product | no |
| `price` | FLOAT64 | viewed, added | Catalogue price shown, € | no |
| `qty` | INT64 | added | Units added to the cart | no |
| `order_id` | INT64 | placed | Order created; joins `orders.order_id` | no |
| `payment_method` | STRING | placed | `Credit Card` or `PayPal` | no |
| `amount` | FLOAT64 | placed | Order total, € | no |
| `currency` | STRING | placed | Always `EUR` | no |
| `items` | LIST of {`p_id`, `qty`, `price`} | placed | The order's lines | no |
| `_kafka_partition`, `_kafka_offset` | INT32, INT64 | all | Where the message was in Kafka. Unique per message: two rows with the same pair are the consumer re-delivering after a crash | no |
| `_received_at` | STRING (ISO 8601, UTC) | all | When our consumer read it | no |

## Dead letter queue — `bronze/_dlq/clickstream/`, partitioned by `received_date`

| Column | Type | Meaning | Personal data |
|---|---|---|---|
| `raw` | STRING | The message exactly as received (decoded as UTF-8) | **Free text**: a rejected event can still hold a `buyer_id` |
| `reason` | STRING | Why it was rejected: not JSON, unknown `schema_version`, or the schema errors | no |
| `received_at` | STRING (ISO 8601, UTC) | When the consumer read it | no |
| `kafka_topic`, `kafka_partition`, `kafka_offset`, `kafka_key` | STRING, INT32, INT64, STRING | Where it came from; the key is the producer's `buyer_id` | `kafka_key`: **Pseudonymous** |
