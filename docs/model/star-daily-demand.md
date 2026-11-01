# Star schema: daily demand

The table the ML team asked for: **units sold per product, per country, per
day**, to train a demand-forecasting model. A sketch, built for real with tests
in lesson 5.

## 1. Business process

**Selling products**: a buyer places an order, and each order line records how
many units of one product were bought, at which price. We measure what was
ordered, not what was paid for or delivered: payment and shipment are separate
processes, with their own dates.

## 2. Grain

**One row per product, per country, per order date.**

Key: (`p_id`, `country`, `order_date`), tested for uniqueness in lesson 5.

A row exists only where at least one unit was sold. Days with zero sales are
**absent, not zero**: the ML team must fill them in, or we add a dense version
later (product × country × every day) if they ask for it.

## 3. Dimensions

| Dimension | Key | Attributes | Source |
|---|---|---|---|
| `dim_product` | `p_id` | product name, category, current catalogue price | `product`, `category` |
| `dim_date` | `order_date` | day of week, ISO week, week of year, month, quarter, year | generated (calendar) |
| `dim_country` | `country` | country name, ISO code | distinct values of `shipping_details.country` (six countries: FR, DE, IT, ES, NL, BE) |

`dim_date` carries the week of year because the order history follows a weekly
seasonality index: it is the first feature a forecasting model will want.

The seller cannot be a dimension at this grain: an order line does not record
which seller sold the product.

## 4. Facts

| Fact | Definition | Additive? |
|---|---|---|
| `units_sold` | `SUM(order_items.qty)` | **Yes**, across every dimension |
| `revenue_eur` | `SUM(order_items.qty × order_items.price_at_purchase)` | **Yes**, across every dimension |
| `order_lines` | `COUNT(*)` of order lines | Yes across days and countries. Across products it counts order lines, not orders: an order with three products counts three times |
| `avg_unit_price` | `revenue_eur / units_sold` | **No**. Recomputed from the two sums at any level, never summed or averaged |

## Diagram

```mermaid
erDiagram
  FCT_DAILY_DEMAND }o--|| DIM_PRODUCT : "p_id"
  FCT_DAILY_DEMAND }o--|| DIM_DATE : "order_date"
  FCT_DAILY_DEMAND }o--|| DIM_COUNTRY : "country"

  FCT_DAILY_DEMAND {
    string p_id PK, FK
    string country PK, FK
    date order_date PK, FK
    int units_sold
    numeric revenue_eur
    int order_lines
  }
  DIM_PRODUCT {
    string p_id PK
    string p_name
    string category
    numeric catalogue_price
  }
  DIM_DATE {
    date order_date PK
    int iso_week
    int month
    int year
    string day_of_week
  }
  DIM_COUNTRY {
    string country PK
    string country_name
  }
```

## How a row is built, and the traps on the way

```
order_items ──(order_id)──> orders ──(buyer_id = c_id)──> customer_shipping ──(address_id)──> shipping_details.country
     │                         └─ order_date
     └─(p_id)──> product
```

- **Duplicate orders.** Every order exists twice in the source, the twin dated
  0 to 4 days later with the same buyer, payment and lines. Counted as is,
  `units_sold` is doubled and spread over the wrong days. Deduplication happens
  in silver, before this table.
- **The address fan-out.** A buyer has 1, 2 or 3 shipping addresses. Joining
  orders to addresses without filtering multiplies order lines by up to three.
  Rule: keep only the address with `is_default = '1'`. All of a buyer's
  addresses are in the same country, so the choice does not change the country,
  only the row count.
- **Zero-priced lines.** Five products priced below half a cent round to €0.00
  on the order line: they count in `units_sold` but add nothing to
  `revenue_eur`.

## What the platform must carry from the first ingestion

Lesson 3's ingestion must bring at least these columns into bronze, or this
table cannot be built:

| Table | Columns |
|---|---|
| `orders` | `order_id`, `buyer_id`, `payment_id`, `order_date` |
| `order_items` | `order_id`, `p_id`, `qty`, `price_at_purchase` |
| `customer_shipping` | `c_id`, `address_id`, `is_default` |
| `shipping_details` | `address_id`, `country` |
| `product` | `p_id`, `p_name`, `price`, `category_id` |
| `category` | `category_id`, category name |

`payment_id` is not used by this table, but it is needed to tell a duplicate
order from a genuine repeat purchase.

The country needs only `shipping_details.country`: the street, phone and
postcode in the same table are personal data that this table does not need,
and do not travel past silver.