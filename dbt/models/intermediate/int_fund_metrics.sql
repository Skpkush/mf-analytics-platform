-- Every metric for every fund, as of one day. Returns, volatility, falls, alpha and
-- Treynor are decimals. Too little history gives an empty value, never a guess.
{%- set risk = var('risk_years') %}
{%- set market = var('market_years') %}
WITH as_of AS (
    SELECT * FROM {{ ref('int_as_of_date') }}
),

days AS (
    SELECT *, SUM(annual_rate) OVER (ORDER BY day_number) AS rate_total
    FROM {{ ref('int_trading_days') }}
),

growth AS (
    SELECT
        scheme_code,
        years,
        end_nav / start_nav - 1 AS total_return,
        POWER(end_nav / start_nav, {{ var('days_per_year') }} / (end_date - start_date)) - 1
            AS cagr
    FROM {{ ref('int_fund_windows') }}
    WHERE has_enough
),

growth_wide AS (
    SELECT
        scheme_code,
        {%- for years in var('min_returns') %}
        MAX(total_return) FILTER (WHERE years = {{ years }}) AS return_{{ years }}y,
        MAX(cagr) FILTER (WHERE years = {{ years }}) AS cagr_{{ years }}y{{ "," if not loop.last }}
        {%- endfor %}
    FROM growth
    GROUP BY scheme_code
),

risk AS (
    SELECT
        scheme_code,
        STDDEV_SAMP(daily_return) * SQRT({{ var('trading_days') }}) AS volatility,
        AVG(daily_return - annual_rate / {{ var('trading_days') }}) AS mean_excess,
        STDDEV_SAMP(daily_return - annual_rate / {{ var('trading_days') }}) AS excess_spread,
        -- Averages over all days, with gains counted as zero.
        SQRT(AVG(POWER(LEAST(daily_return - annual_rate / {{ var('trading_days') }}, 0), 2)))
            * SQRT({{ var('trading_days') }}) AS downside
    FROM {{ ref('int_daily_returns') }} AS navs
    INNER JOIN {{ ref('int_fund_windows') }} AS windows USING (scheme_code)
    INNER JOIN days USING (day_number)
    CROSS JOIN as_of
    WHERE windows.years = {{ risk }}
        AND windows.has_enough
        AND navs.nav_date > windows.target_date
        AND navs.nav_date <= as_of.as_of_date
        AND navs.daily_return IS NOT NULL
    GROUP BY scheme_code
),

slopes AS (
    SELECT scheme_code, REGR_SLOPE(daily_return, nifty_50_return) AS beta
    FROM {{ ref('int_daily_returns') }} AS navs
    INNER JOIN {{ ref('int_fund_windows') }} AS windows USING (scheme_code)
    INNER JOIN days USING (day_number)
    CROSS JOIN as_of
    WHERE windows.years = {{ market }}
        AND windows.has_enough
        AND navs.nav_date > windows.target_date
        AND navs.nav_date <= as_of.as_of_date
        AND navs.follows_trading_day
    GROUP BY scheme_code
),

-- Nifty 50 and the repo rate over each fund's own start and end dates.
market AS (
    SELECT
        windows.scheme_code,
        POWER(
            last_day.nifty_50 / first_day.nifty_50,
            {{ var('days_per_year') }} / (windows.end_date - windows.start_date)
        ) - 1 AS nifty_cagr,
        (last_day.rate_total - first_day.rate_total) / (windows.end_day - windows.start_day)
            AS average_rate
    FROM {{ ref('int_fund_windows') }} AS windows
    INNER JOIN days AS first_day ON windows.start_day = first_day.day_number
    INNER JOIN days AS last_day ON windows.end_day = last_day.day_number
    WHERE windows.years = {{ market }} AND windows.has_enough
),

peaks AS (
    SELECT
        scheme_code,
        years,
        nav_adj / MAX(nav_adj) OVER (
            PARTITION BY scheme_code, years ORDER BY nav_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) - 1 AS fall
    FROM {{ ref('int_daily_returns') }} AS navs
    INNER JOIN {{ ref('int_fund_windows') }} AS windows USING (scheme_code)
    CROSS JOIN as_of
    WHERE windows.years IN (1, 3)
        AND windows.has_enough
        AND navs.nav_date BETWEEN windows.start_date AND as_of.as_of_date
),

falls AS (
    SELECT
        scheme_code,
        MIN(fall) FILTER (WHERE years = 1) AS max_drawdown_1y,
        MIN(fall) FILTER (WHERE years = 3) AS max_drawdown_3y
    FROM peaks
    GROUP BY scheme_code
),

-- Treynor uses the average repo rate over the weekdays of the last year.
weekdays AS (
    SELECT CAST(day AS DATE) AS weekday
    FROM as_of
    CROSS JOIN GENERATE_SERIES(
        CAST(as_of_date - INTERVAL 1 YEAR AS TIMESTAMP),
        CAST(as_of_date AS TIMESTAMP),
        INTERVAL 1 DAY
    ) AS series (day)
    WHERE ISODOW(day) <= 5
),

year_rate AS (
    SELECT AVG(annual_rate) AS average_rate
    FROM weekdays
    ASOF INNER JOIN {{ ref('stg_reference__risk_free_rate') }} AS rates
        ON weekdays.weekday >= rates.effective_date
)

SELECT
    funds.scheme_code,
    as_of.as_of_date,
    growth_wide.* EXCLUDE (scheme_code),
    risk.volatility AS volatility_{{ risk }}y,
    -- Cash funds barely vary, so dividing by that gives huge, meaningless numbers.
    CASE WHEN NOT funds.is_cash_fund AND excess_spread > {{ var('min_std') }}
        THEN mean_excess / excess_spread * SQRT({{ var('trading_days') }}) END AS sharpe,
    CASE WHEN NOT funds.is_cash_fund AND downside > {{ var('min_std') }}
        THEN mean_excess * {{ var('trading_days') }} / downside END AS sortino,
    slopes.beta,
    growth_wide.cagr_{{ market }}y - (
        market.average_rate + slopes.beta * (market.nifty_cagr - market.average_rate)
    ) AS alpha,
    falls.max_drawdown_1y,
    falls.max_drawdown_3y,
    -- Rounded to 4 places as a percent, like the Python version, then stored as a decimal.
    CASE WHEN NOT funds.is_cash_fund AND slopes.beta <> 0
        THEN ROUND((growth_wide.cagr_1y * 100 - year_rate.average_rate * 100) / slopes.beta, 4)
            / 100 END AS treynor,
    funds.ineligible_reason,
    funds.is_metric_eligible
FROM {{ ref('int_fund_eligibility') }} AS funds
CROSS JOIN as_of
CROSS JOIN year_rate
LEFT JOIN growth_wide USING (scheme_code)
LEFT JOIN risk USING (scheme_code)
LEFT JOIN slopes USING (scheme_code)
LEFT JOIN market USING (scheme_code)
LEFT JOIN falls USING (scheme_code)
