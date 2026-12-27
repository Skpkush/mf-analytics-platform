-- Nifty 50 trading days, with the index level and the repo rate in force.
WITH days AS (
    SELECT price_date AS trading_date, price AS nifty_50
    FROM {{ ref('stg_yahoo__prices') }}
    WHERE ticker = '{{ var("benchmark_ticker") }}'
)

SELECT
    days.trading_date,
    ROW_NUMBER() OVER (ORDER BY days.trading_date) AS day_number,
    days.nifty_50,
    days.nifty_50 / LAG(days.nifty_50) OVER (ORDER BY days.trading_date) - 1 AS nifty_50_return,
    rates.annual_rate
FROM days
ASOF LEFT JOIN {{ ref('stg_reference__risk_free_rate') }} AS rates
    ON days.trading_date >= rates.effective_date
