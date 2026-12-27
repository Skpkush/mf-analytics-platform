-- SYNTHETIC holdings: units bought minus units sold, valued at the latest adjusted NAV.
WITH held AS (
    SELECT
        investor_key,
        fund_key,
        SUM(CASE WHEN type = 'Redemption' THEN -units ELSE units END) AS units_held
    FROM {{ ref('fct_transactions_demo') }}
    GROUP BY investor_key, fund_key
    HAVING units_held > 0.0001  -- Smaller amounts are only rounding.
),

prices AS (
    SELECT labels.fund_key, ARG_MAX(navs.nav_adj, navs.nav_date) AS nav_adj
    FROM {{ ref('int_fund_navs') }} AS navs
    INNER JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
    CROSS JOIN {{ ref('int_as_of_date') }} AS as_of
    WHERE navs.nav_adj IS NOT NULL AND navs.nav_date <= as_of.as_of_date
    GROUP BY labels.fund_key
)

SELECT
    held.investor_key,
    held.fund_key,
    held.units_held,
    held.units_held * prices.nav_adj AS aum_inr,
    TRUE AS is_synthetic
FROM held
LEFT JOIN prices USING (fund_key)
