-- Every scheme on AMFI's current list, then every Yahoo ETF and index.
WITH yahoo AS (
    SELECT prices.*
    FROM {{ ref('stg_yahoo__prices') }} AS prices
    INNER JOIN {{ ref('int_fund_navs') }} AS navs
        ON prices.ticker = navs.scheme_code AND prices.price_date = navs.nav_date
)

SELECT
    scheme_code,
    scheme_name,
    amc,
    amfi_category,
    'amfi' AS source,
    nav AS latest_nav,
    nav_date AS latest_nav_date
FROM {{ ref('stg_amfi__schemes') }}
UNION ALL
SELECT
    ticker,
    ANY_VALUE(fund_name),
    NULL,
    '',
    ANY_VALUE(source),
    ARG_MAX(price, price_date),
    MAX(price_date)
FROM yahoo
GROUP BY ticker
