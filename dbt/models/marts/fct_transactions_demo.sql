-- SYNTHETIC transactions. Amounts and units are positive for redemptions too.
SELECT
    ROW_NUMBER() OVER (
        ORDER BY trades.transacted_at, trades.investor_id, trades.scheme_code,
            trades.file_row_number
    ) AS transaction_key,
    CAST(LTRIM(trades.investor_id, 'INV') AS BIGINT) AS investor_key,
    labels.fund_key,
    {{ date_key('trades.transacted_at') }} AS date_key,
    trades.transaction_type AS type,
    trades.amount,
    trades.units,
    trades.is_synthetic
FROM {{ ref('stg_demo__transactions') }} AS trades
INNER JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
