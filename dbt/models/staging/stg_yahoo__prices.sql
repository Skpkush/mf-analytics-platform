-- ETF prices and index levels in one list.
WITH combined AS (
    SELECT ticker, fund_name, 'yahoo_etf' AS source, date, close
    FROM {{ source('yahoo', 'yahoo_funds') }}
    WHERE filename = {{ newest_file('raw', 'yahoo_funds') }}
    UNION ALL
    SELECT ticker, fund_name, 'yahoo_benchmark' AS source, date, close
    FROM {{ source('yahoo', 'yahoo_benchmark') }}
    WHERE filename = {{ newest_file('raw', 'yahoo_benchmark') }}
),

numbered AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY source, ticker ORDER BY date DESC) AS rows_from_end
    FROM combined
)

SELECT
    ticker,
    fund_name,
    source,
    CAST(date AT TIME ZONE 'Asia/Kolkata' AS DATE) AS price_date,
    close AS price
FROM numbered
-- The last day can be empty because the market had not settled. An empty price
-- anywhere else is kept, so the not_null test fails and someone looks at it.
WHERE NOT (rows_from_end = 1 AND close IS NULL)
