-- Which funds can be compared, with the first reason for each one that can't.
WITH as_of AS (
    SELECT as_of_date, CAST(as_of_date - INTERVAL 1 YEAR AS DATE) AS year_start
    FROM {{ ref('int_as_of_date') }}
),

last_navs AS (
    SELECT scheme_code, MAX(nav_date) AS last_nav_date
    FROM {{ ref('int_fund_navs') }}
    CROSS JOIN as_of
    WHERE nav_adj IS NOT NULL AND nav_date <= as_of_date
    GROUP BY scheme_code
),

year_days AS (
    SELECT COUNT(*) AS day_count
    FROM {{ ref('int_trading_days') }}
    CROSS JOIN as_of
    WHERE trading_date > year_start AND trading_date <= as_of_date
),

year_navs AS (
    SELECT scheme_code, COUNT(*) AS nav_count
    FROM {{ ref('int_daily_returns') }}
    CROSS JOIN as_of
    WHERE nav_date > year_start AND nav_date <= as_of_date
    GROUP BY scheme_code
),

unresolved AS (
    SELECT DISTINCT scheme_code
    FROM {{ ref('int_fund_navs') }}
    WHERE quality_flag IN ('needs_review', 'exclude_reviewed')
),

named AS (
    SELECT
        *,
        -- "Dividend Yield" is a kind of equity fund, not a payout option.
        REGEXP_REPLACE(scheme_name, 'dividend\s+yield', ' ', 'gi') AS option_text
    FROM {{ ref('int_fund_list') }}
),

checks AS (
    SELECT
        named.scheme_code,
        named.source,
        COALESCE(last_nav_date >= as_of_date - {{ var('live_within_days') }}, FALSE) AS is_live,
        (
            REGEXP_MATCHES(scheme_name, 'growth', 'i')
            OR REGEXP_MATCHES(amfi_category, '\bETFs?\b', 'i')
        ) AND NOT REGEXP_MATCHES(  -- Unclaimed plans hold money nobody has collected.
            option_text,
            'idcw|dividend|bonus|payout|reinvest|income distribution|segregated|unclaimed',
            'i'
        ) AS is_growth_or_etf,
        REGEXP_MATCHES(
            scheme_name || ' | ' || amfi_category, 'liquid|overnight|money market', 'i'
        ) AS is_cash_fund,
        COALESCE(nav_count, 0) / day_count AS coverage_1y,
        unresolved.scheme_code IS NOT NULL AS has_unresolved_move
    FROM named
    CROSS JOIN as_of
    CROSS JOIN year_days
    LEFT JOIN last_navs USING (scheme_code)
    LEFT JOIN year_navs USING (scheme_code)
    LEFT JOIN unresolved ON named.scheme_code = unresolved.scheme_code
)

SELECT
    scheme_code,
    is_live,
    is_cash_fund,
    -- A fund without recent NAVs is not measured, so it has no coverage.
    CASE WHEN is_live THEN coverage_1y END AS coverage_1y,
    CASE
        -- An ETF with both a NAV and a market price must not be counted twice.
        WHEN source <> 'amfi' THEN 'market price, not a NAV'
        WHEN NOT is_live THEN 'not live'
        WHEN NOT is_growth_or_etf THEN 'not a growth plan or ETF'
        WHEN coverage_1y < {{ var('min_coverage') }} THEN 'less than 95% of days in the last year'
        WHEN has_unresolved_move THEN 'unresolved large move'
        ELSE ''
    END AS ineligible_reason,
    ineligible_reason = '' AS is_metric_eligible
FROM checks
