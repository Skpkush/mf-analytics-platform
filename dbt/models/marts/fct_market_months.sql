-- Each fund's average monthly return in months when the Nifty 50 rose and when it fell.
WITH monthly AS (
    SELECT
        prices.fund_key,
        usable.scheme_code,
        prices.month_end_date,
        CASE
            WHEN DATEDIFF('month', LAG(month_end_date) OVER by_month, month_end_date) = 1
                THEN nav_adj / LAG(nav_adj) OVER by_month - 1
        END AS month_return
    FROM {{ ref('fct_nav_monthly') }} AS prices
    INNER JOIN {{ ref('int_comparable_funds') }} AS usable USING (fund_key)
    WINDOW by_month AS (PARTITION BY prices.fund_key ORDER BY month_end_date)
),

nifty AS (
    SELECT month_end_date, month_return AS nifty_return
    FROM monthly
    WHERE scheme_code = '{{ var("benchmark_ticker") }}'
)

SELECT
    fund_key,
    COUNT(month_return) FILTER (WHERE nifty_return > 0) AS months_rising,
    COUNT(month_return) FILTER (WHERE nifty_return < 0) AS months_falling,
    AVG(month_return) FILTER (WHERE nifty_return > 0) AS return_rising,
    AVG(month_return) FILTER (WHERE nifty_return < 0) AS return_falling
FROM monthly
INNER JOIN nifty USING (month_end_date)
GROUP BY fund_key
-- Three years of months, so one good or bad month doesn't decide the average.
HAVING months_rising + months_falling >= 36
