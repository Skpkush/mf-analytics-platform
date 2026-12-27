-- SYNTHETIC investor transactions, made by scripts/transformation/clean_transactions.py.
SELECT
    investor_id,
    scheme_code,
    transaction_date AS transacted_at,
    transaction_type,
    amount,
    units,
    nav_at_transaction,
    file_row_number,
    TRUE AS is_synthetic
FROM {{ source('demo', 'transactions_clean') }}
WHERE filename = {{ newest_file('processed', 'transactions_clean') }}
