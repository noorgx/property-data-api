# 3. dbt for cleaning and marts; incremental fact table

Date: 2026-12-15. Status: accepted.

## Decision
- Staging views label codes (D/S/T/F/O, F/L), build the address and outward code, flag category B sales.
- `fct_sales` is incremental (merge on `transaction_id`, rows with `updated_at` after the last build); deletions arrive
  as `is_deleted`. Indexes for the API's three access paths are post-hooks.
- `district_monthly` uses category A only, so repossessions and portfolio sales do not skew medians.
- Tests: unique/not null keys, accepted values, positive prices, unique (district, month), no future dates, and a
  median/mean sanity check. A failing test fails the DAG before publish: bad data never reaches customers.
- dbt runs in its own virtualenv in the Airflow image so its pins never conflict with Airflow's.
