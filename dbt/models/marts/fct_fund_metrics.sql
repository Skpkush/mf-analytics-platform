-- The latest metrics of every fund. Returns, volatility, falls, alpha and Treynor are decimals.
SELECT
    labels.fund_key,
    {{ date_key('metrics.as_of_date') }} AS as_of_date_key,
    metrics.* EXCLUDE (scheme_code, as_of_date),
    CASE
        WHEN volatility_1y IS NULL THEN NULL
        WHEN volatility_1y * 100 < 5 THEN 'Very Low'
        WHEN volatility_1y * 100 < 10 THEN 'Low'
        WHEN volatility_1y * 100 < 18 THEN 'Medium'
        WHEN volatility_1y * 100 < 30 THEN 'High'
        ELSE 'Very High'
    END AS risk_tier,
    funds.latest_nav,
    CAST(funds.latest_nav_date AS TIMESTAMP) AS latest_nav_date
FROM {{ ref('int_fund_metrics') }} AS metrics
INNER JOIN {{ ref('int_fund_list') }} AS funds USING (scheme_code)
INNER JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
