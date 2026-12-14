-- Singular test: a transfer date after today means a parsing error.
select transaction_id, transfer_date from {{ ref('fct_sales') }} where transfer_date > current_date
