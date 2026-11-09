# Data governance

What every column we keep is, who owns it, who may read it, and how far the
platform actually enforces that. Lesson 10; the decision behind it is
[ADR-0010](adr/0010-data-classification.md), erasing a person is
[runbooks/erasure.md](runbooks/erasure.md).

Measured on **2026-11-08**, signed in as `ymartini@albertschool.com`. Raw
outputs in [`governance/results/`](../governance/results/), from the scripts in
[`governance/`](../governance/) (all read-only except where stated).

## 1. Classification policy

### The classes

| Class | What belongs in it | Example | Enforced how |
|---|---|---|---|
| **public** | Data the marketplace publishes anyway: catalogue, calendar, countries, aggregates over many people | `p_name`, `catalogue_price`, `dim_date.*` | nothing needed |
| **internal** | Business facts with no personal content: ids of things, dates, quantities, amounts, pipeline metadata | `order_date`, `qty`, `_extracted_at` | dataset access |
| **pii.pseudonymous** | An identifier that points to one person once joined: personal data under GDPR, but no name or contact in it | `buyer_id`, `c_id`, `address_id`, `payment_id` | dataset access; never in gold |
| **pii.location** | Location finer than a country: identifying in combination | `zip`, `city`, `state` | policy tag `pii-location` |
| **pii.contact** | Identifies or reaches a person on its own | `phone`, `street_address` | policy tag `pii-contact` |
| **unclassified** | Free text a person wrote. It may contain a name, a phone, an address or nothing at all, and we have not looked inside it: **we cannot tell** | `review.r_desc`, `review.title`, `product.p_desc` | dataset access only; never in gold |

Tags are named for what the data **is**, never for who may see it: the
audience changes, the data does not. The two `pii.*` classes that are tagged
live in the taxonomy `ytno-data-classes`
([`infra/terraform/governance.tf`](../infra/terraform/governance.tf)).

### The owners

An owner is a role that can answer questions about a column.

| Owner | Who today | Answers for |
|---|---|---|
| **ingestion owner** | Oussama Oubenal (runs the Airflow machine, the only bronze writer since L07) | every table in `ytno_warehouse` that the pipeline loads, and bronze |
| **transformation owner** | Yannick Martini (wrote the dbt models; owner of the three datasets) | `ytno_silver`, `ytno_gold`, and the lesson 4 copies in `ytno_warehouse` |
| **access owner** | Yannick Martini (`dataset_owner` in Terraform) | the access matrix, and every exception to it |

### Every column

173 columns in 30 tables and views on 2026-11-08
([`inventory`](../governance/results/inventory-2026-11-08.txt)):
94 internal, 45 public, 22 pii.pseudonymous, 3 pii.location, 2 pii.contact,
**7 unclassified**. Gold holds no personal class at all: no identifier, no
location finer than a country, no free text. That was decided in lesson 5
(`stg_shipping_details` drops the address; `fct_order_items` carries the
country, not the buyer) and is checked here column by column.

| Dataset | Table | Column | Class | Owner | Enforced | Why |
|---|---|---|---|---|---|---|
| ytno_gold | daily_demand_published | `order_date` | internal | transformation owner |  | no personal content |
| ytno_gold | daily_demand_published | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | daily_demand_published | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | daily_demand_published | `units_sold` | internal | transformation owner |  | no personal content |
| ytno_gold | daily_demand_published | `revenue_eur` | internal | transformation owner |  | no personal content |
| ytno_gold | daily_demand_published | `order_lines` | internal | transformation owner |  | no personal content |
| ytno_gold | daily_demand_published | `published_at` | internal | transformation owner |  | pipeline metadata |
| ytno_gold | dim_country | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_country | `country_name` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `date_day` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `iso_year` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `iso_week` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `month` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `quarter` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `year` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `day_of_week` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_date | `is_weekend` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_product | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_product | `p_name` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_product | `category_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_product | `catalogue_price` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | dim_product | `review_count` | public | transformation owner |  | aggregate over many reviews |
| ytno_gold | dim_product | `avg_rating` | public | transformation owner |  | aggregate over many reviews |
| ytno_gold | fct_daily_demand | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | fct_daily_demand | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | fct_daily_demand | `order_date` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_daily_demand | `units_sold` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_daily_demand | `revenue_eur` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_daily_demand | `order_lines` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_order_items | `order_id` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_order_items | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | fct_order_items | `order_date` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_order_items | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_gold | fct_order_items | `qty` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_order_items | `unit_price` | internal | transformation owner |  | no personal content |
| ytno_gold | fct_order_items | `revenue` | internal | transformation owner |  | no personal content |
| ytno_silver | int_buyer_country | `c_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person |
| ytno_silver | int_buyer_country | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | int_buyer_country | `country_name` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | int_orders_deduplicated | `order_id` | internal | transformation owner |  | no personal content |
| ytno_silver | int_orders_deduplicated | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_silver | int_orders_deduplicated | `payment_id` | pii.pseudonymous | transformation owner |  | points at one person's payment card record |
| ytno_silver | int_orders_deduplicated | `order_date` | internal | transformation owner |  | no personal content |
| ytno_silver | int_orders_deduplicated | `is_twin` | internal | transformation owner |  | no personal content |
| ytno_silver | int_product_ratings | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | int_product_ratings | `review_count` | public | transformation owner |  | aggregate over many reviews |
| ytno_silver | int_product_ratings | `avg_rating` | public | transformation owner |  | aggregate over many reviews |
| ytno_silver | stg_customer_shipping | `address_id` | pii.pseudonymous | transformation owner |  | points at one person's address |
| ytno_silver | stg_customer_shipping | `c_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person |
| ytno_silver | stg_customer_shipping | `is_default` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_order_items | `order_id` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_order_items | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_order_items | `qty` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_order_items | `unit_price` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_orders | `order_id` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_orders | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_silver | stg_orders | `payment_id` | pii.pseudonymous | transformation owner |  | points at one person's payment card record |
| ytno_silver | stg_orders | `discount_id` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_orders | `order_date` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_product | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_product | `p_name` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_product | `catalogue_price` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_product | `stock_qty` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_product | `category_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_product_reviews | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_product_reviews | `review_id` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_review | `review_id` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_review | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_silver | stg_review | `review_text` | **unclassified** | transformation owner |  | free text, copied from review.r_desc |
| ytno_silver | stg_review | `review_title` | **unclassified** | transformation owner |  | free text, copied from review.title |
| ytno_silver | stg_review | `rating` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_review | `seller_product_flag` | internal | transformation owner |  | no personal content |
| ytno_silver | stg_shipping_details | `address_id` | pii.pseudonymous | transformation owner |  | points at one person's address |
| ytno_silver | stg_shipping_details | `country_name` | public | transformation owner |  | published catalogue or calendar data |
| ytno_silver | stg_shipping_details | `country_code` | public | transformation owner |  | published catalogue or calendar data |
| ytno_warehouse | customer_shipping | `address_id` | pii.pseudonymous | ingestion owner |  | points at one person's address |
| ytno_warehouse | customer_shipping | `c_id` | pii.pseudonymous | ingestion owner |  | pseudonymous: one person |
| ytno_warehouse | customer_shipping | `is_default` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | customer_shipping | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | customer_shipping | `ingest_date` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | ext_clickstream | `schema_version` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `event_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `event_type` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `event_time` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `emitted_at` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `session_id` | pii.pseudonymous | ingestion owner |  | one person's browsing session |
| ytno_warehouse | ext_clickstream | `buyer_id` | pii.pseudonymous | ingestion owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | ext_clickstream | `p_id` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | ext_clickstream | `price` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | ext_clickstream | `qty` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `order_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `payment_method` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `amount` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `currency` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `items` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | ext_clickstream | `_kafka_partition` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | ext_clickstream | `_kafka_offset` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | ext_clickstream | `_received_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | ext_clickstream | `event_date` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | mv_daily_demand | `order_date` | internal | transformation owner |  | no personal content |
| ytno_warehouse | mv_daily_demand | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_warehouse | mv_daily_demand | `units` | internal | transformation owner |  | no personal content |
| ytno_warehouse | mv_daily_demand | `order_lines` | internal | transformation owner |  | no personal content |
| ytno_warehouse | mv_daily_demand | `revenue` | internal | transformation owner |  | no personal content |
| ytno_warehouse | order_items | `order_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | order_items | `p_id` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | order_items | `qty` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | order_items | `price_at_purchase` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | order_items | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | order_items | `order_month` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | order_items_p | `order_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | order_items_p | `p_id` | public | transformation owner |  | published catalogue or calendar data |
| ytno_warehouse | order_items_p | `qty` | internal | transformation owner |  | no personal content |
| ytno_warehouse | order_items_p | `price_at_purchase` | internal | transformation owner |  | no personal content |
| ytno_warehouse | order_items_p | `order_date` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders | `order_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | orders | `buyer_id` | pii.pseudonymous | ingestion owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | orders | `discount_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | orders | `payment_id` | pii.pseudonymous | ingestion owner |  | points at one person's payment card record |
| ytno_warehouse | orders | `order_date` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | orders | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | orders | `order_month` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | orders_p | `order_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_p | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | orders_p | `discount_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_p | `payment_id` | pii.pseudonymous | transformation owner |  | points at one person's payment card record |
| ytno_warehouse | orders_p | `order_date` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_p | `_extracted_at` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | orders_p | `order_month` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | orders_pd | `order_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_pd | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | orders_pd | `discount_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_pd | `payment_id` | pii.pseudonymous | transformation owner |  | points at one person's payment card record |
| ytno_warehouse | orders_pd | `order_date` | internal | transformation owner |  | no personal content |
| ytno_warehouse | orders_pd | `_extracted_at` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | orders_pd | `order_month` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | product | `p_id` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | product | `p_name` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | product | `p_desc` | **unclassified** | ingestion owner |  | free text written by a seller |
| ytno_warehouse | product | `price` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | product | `qty` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | product | `category_id` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | product | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | product | `ingest_date` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | product_reviews | `p_id` | public | ingestion owner |  | published catalogue or calendar data |
| ytno_warehouse | product_reviews | `review_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | product_reviews | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | product_reviews | `ingest_date` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | review | `review_id` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | review | `buyer_id` | pii.pseudonymous | ingestion owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | review | `r_desc` | **unclassified** | ingestion owner |  | free text written by a customer: may contain anything |
| ytno_warehouse | review | `title` | **unclassified** | ingestion owner |  | free text written by a customer |
| ytno_warehouse | review | `rating` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | review | `seller_product_flag` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | review | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | review | `ingest_date` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | review_c | `review_id` | internal | transformation owner |  | no personal content |
| ytno_warehouse | review_c | `buyer_id` | pii.pseudonymous | transformation owner |  | pseudonymous: one person, via customer |
| ytno_warehouse | review_c | `r_desc` | **unclassified** | transformation owner |  | free text written by a customer: may contain anything |
| ytno_warehouse | review_c | `title` | **unclassified** | transformation owner |  | free text written by a customer |
| ytno_warehouse | review_c | `rating` | internal | transformation owner |  | no personal content |
| ytno_warehouse | review_c | `seller_product_flag` | internal | transformation owner |  | no personal content |
| ytno_warehouse | review_c | `_extracted_at` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | review_c | `ingest_date` | internal | transformation owner |  | pipeline metadata |
| ytno_warehouse | shipping_details | `address_id` | pii.pseudonymous | ingestion owner |  | points at one person's address |
| ytno_warehouse | shipping_details | `street_address` | **pii.contact** | ingestion owner | tag `pii-contact` | identifies a person's door on its own |
| ytno_warehouse | shipping_details | `city` | **pii.location** | ingestion owner | tag `pii-location` | with zip, narrows a household to a few doors |
| ytno_warehouse | shipping_details | `state` | **pii.location** | ingestion owner | tag `pii-location` | finer than a country |
| ytno_warehouse | shipping_details | `zip` | **pii.location** | ingestion owner | tag `pii-location` | a postcode identifies in combination |
| ytno_warehouse | shipping_details | `country` | internal | ingestion owner |  | no personal content |
| ytno_warehouse | shipping_details | `phone` | **pii.contact** | ingestion owner | tag `pii-contact` | reaches a person on its own |
| ytno_warehouse | shipping_details | `_extracted_at` | internal | ingestion owner |  | pipeline metadata |
| ytno_warehouse | shipping_details | `ingest_date` | internal | ingestion owner |  | pipeline metadata |


**Not in BigQuery, so not in this table:** bronze. The legacy export in
`bronze/legacy_csv/` holds tables never loaded into the warehouse, among them
`customer` (`fname`, `lname`, `email`, `phone`: pii.contact) and
`payment_details`; [data-dictionary.md](data-dictionary.md) classifies every
bronze column. A Parquet file cannot carry a column tag: bronze is protected
by the bucket's IAM only (section 3).

## 2. Access matrix

| Role | public | internal | pii.pseudonymous | pii.location | pii.contact | unclassified |
|---|---|---|---|---|---|---|
| **Engineer** (the four members) | read | read | read (silver: joins need it) | **no** | **no** | read (to check what is in it) |
| **Pipeline** (Airflow + dbt) | read | read | read | **no** | **no** | read (`stg_review` keeps the text) |
| **ML team** (service account, lesson 2) | read, gold only | read, gold only | **no** | **no** | **no** | **no** |
| **Analyst** | read, gold only | read, gold only | **no** | **no** | **no** | **no** |
| **Rest of the cohort** | **no** | **no** | **no** | **no** | **no** | **no** |
| Teaching team (`projectOwners`) | owner of the project; reads everything | | | | | |

Why nobody, not even an engineer, reads `pii.contact` or `pii.location`: **no
job needs them**. Before tagging we checked every job that read
`shipping_details` in 180 days
([`who-reads`](../governance/results/who-reads-2026-11-08.txt)): only dbt, as
Yannick and Oussama, through `stg_shipping_details`, which selects
`address_id` and `country` only. Nobody ever ran a query naming the phone or
the street.

**What to do when a "no" is a real need:**

| Who | Needs | Route |
|---|---|---|
| Engineer or pipeline | pii.contact / pii.location, for example to answer a customer's access request | A GitHub issue to the access owner with the reason and an end date. If accepted: a pull request adding `roles/datacatalog.categoryFineGrainedReader` on that one policy tag, for that one person, reviewed by another member, removed by a second pull request at the end date. Git history is the register of every exception |
| ML team | anything outside gold | No exception: gold is shaped for them. A new need is a new gold model (reviewed like any model), not access to silver |
| Analyst | pii.pseudonymous (for example, "how many distinct buyers") | An aggregate in gold computed by dbt, never the identifier |
| Rest of the cohort | anything | Ask the group; the answer is a gold extract, not access |

## 3. What is enforced, and how we know

| Control | State on 2026-11-08 | Evidence |
|---|---|---|
| Taxonomy `ytno-data-classes`, tags `pii-contact`, `pii-location`, `FINE_GRAINED_ACCESS_CONTROL` on | **created** with Terraform | `terraform apply`: 3 added, 3 changed |
| `phone`, `street_address` tagged `pii-contact`; `zip`, `city`, `state` tagged `pii-location` (`ytno_warehouse.shipping_details`) | **applied** by `governance/policy_tags.py apply` | [`tags-apply`](../governance/results/tags-apply-2026-11-08.txt) |
| The tags survive the daily reload | **they did not; fixed.** `bq load --replace` takes the schema from the Parquet file and drops every tag. `load_warehouse` now re-applies `governance/schemas/*.json` after the loads and fails if no tag came back | [`tags-reload`](../governance/results/tags-reload-2026-11-08.txt) (all `-`), [`tags-reapply`](../governance/results/tags-reapply-2026-11-08.txt) (5 tags back) |
| **Narrowed grant:** `projectReaders` (READER) and `projectWriters` (WRITER) removed from `ytno_warehouse`, `ytno_silver`, `ytno_gold` | **applied** with Terraform (`access` blocks, authoritative) | `terraform apply`; [`inventory`](../governance/results/inventory-2026-11-08.txt) §2 shows them before |
| Silver and gold never read a tagged column | **true** | `who-reads`; `dbt build` after tagging: `ERROR=0` |
| A read of a tagged column is refused | **not with our accounts: see gap 1** | [`tags-verify`](../governance/results/tags-verify-2026-11-08.txt): all four queries succeed |

**Before**, any student with a role on the shared project could run
`SELECT phone, street_address FROM ytno_warehouse.shipping_details`: BigQuery
gives `projectReaders` READER on every new dataset, and we had never removed
it. The same default gave `projectWriters` WRITER: anyone could have replaced
our tables.

## 4. Gaps between the matrix and what we could enforce

A documented gap is a finding; these are ours.

1. **The tags refuse nobody in the cohort.** After tagging, our own query on
   `phone` still succeeded. Data Catalog says why
   ([`tags-diagnose`](../governance/results/tags-diagnose-2026-11-08.txt)):
   we hold `datacatalog.categories.fineGrainedGet` on both tags, while the
   tags' and the taxonomy's IAM policies are empty (`etag: ACAB`). The
   permission is therefore inherited from a role every student holds on the
   project, which we cannot read (`getIamPolicy` refused) nor change. **The
   matrix says engineers cannot read pii.contact; we could not enforce this,
   because the course grants fine-grained read on the whole project.** The
   classification is in place and would refuse any account without that
   project role, such as the ML service account the matrix describes. We have
   not been able to show a refusal with an account of ours.
2. **Anyone in the cohort can remove the protection.** The same inherited role
   includes `datacatalog.taxonomies.delete`: one API call by any student would
   delete `ytno-data-classes` and leave our schemas pointing at a tag that no
   longer exists, readable by all, looking classified (lesson 10 demo,
   section 8). Only a check that reads the column with an account that should
   be refused would notice; we have none.
3. **Project-level roles are invisible to us.** Removing `projectReaders` and
   `projectWriters` closes the basic roles. A student holding a predefined
   BigQuery role on the project (for example BigQuery Data Viewer) still reads
   every dataset, and we cannot list who does.
4. **We cannot read the Data Access audit log.** `gcloud logging read` returns
   nothing at all for BigQuery, even unfiltered: the private-log viewer role
   is missing. `INFORMATION_SCHEMA.JOBS` replaced it (`who_reads.py`): it shows
   who ran what for 180 days, but not refused attempts.
5. **The pipeline runs as a person.** No service account can be created
   (lesson 8), so "Pipeline" in the matrix is Oussama's account, which is also
   an engineer.
6. **A few seconds without tags every day**, between `load_warehouse`'s load
   and its re-apply. The fix reaches the scheduled pipeline when the Airflow
   machine pulls this branch.
7. **Bronze is not column-protected.** Every member is `objectViewer` on the
   bucket and can read `customer` (names, emails, phones) in the legacy
   export. Narrowing that means a second bucket for personal tables, readable
   by the ingestion owner only: not done.
8. **The 7 unclassified columns are unprotected inside our datasets.** We have
   not scanned them (Sensitive Data Protection would); until then they are
   treated as personal: kept out of gold, read by engineers only.
9. **Data Catalog resources take no labels**: the lesson 9 convention cannot
   reach the taxonomy. Everything else keeps its four labels.

## Change log

| Date | Change | By |
|---|---|---|
| 2026-11-08 | First version: classes, owners, 173 columns, access matrix, enforcement, gaps | Yannick Martini |
| 2026-11-09 | Checked in production: the scheduled run of 2026-11-09 (Airflow, `ytno_daily`) reloaded `shipping_details` with `--replace` and `load_warehouse` put the tags back (`shipping_details: 5 tagged columns`); `bq show --schema` confirms `street_address`, `city`, `state`, `zip`, `phone` tagged and `address_id`, `country` untagged. `dbt_silver` PASS=44 ERROR=0, `dbt_gold` PASS=30 ERROR=0. The run first failed on an expired gcloud sign-in (runbook 3b), not on the tags | Oussama Oubenal |
