{{ config(materialized='view') }}

-- Adjusted AMFI NAVs and Yahoo prices in one list, without bad Yahoo prices.
WITH bad_yahoo AS (
    {{ bad_price_runs(ref('stg_yahoo__prices'), 'ticker', 'price_date', 'price') }}
)

SELECT scheme_code, nav_date, nav_adj, quality_flag
FROM {{ ref('int_nav_adjusted') }}
UNION ALL
SELECT ticker, price_date, price, 'ok'
FROM {{ ref('stg_yahoo__prices') }} AS prices
ANTI JOIN bad_yahoo
    ON prices.ticker = bad_yahoo.fund AND prices.price_date = bad_yahoo.price_day
