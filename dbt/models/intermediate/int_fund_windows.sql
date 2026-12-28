-- The first and last NAV of each fund's 1, 3 and 5 year window.
WITH windows AS (
    SELECT
        as_of_date,
        years,
        min_returns,
        CAST(as_of_date - TO_YEARS(years) AS DATE) AS target_date
    FROM {{ ref('int_as_of_date') }}
    CROSS JOIN (
        VALUES
        {%- for years, minimum in var('min_returns').items() %}
            ({{ years }}, {{ minimum }}){{ "," if not loop.last }}
        {%- endfor %}
    ) AS sizes (years, min_returns)
),

ends AS (
    SELECT
        navs.scheme_code,
        windows.years,
        windows.target_date,
        windows.min_returns,
        COUNT(daily_return) FILTER (WHERE nav_date > target_date) AS return_count,
        -- The last NAV on or before the exact start, or else the first one soon after.
        COALESCE(
            MAX(nav_date) FILTER (
                WHERE nav_date BETWEEN target_date - {{ var('max_start_gap_days') }}
                    AND target_date
            ),
            MIN(nav_date) FILTER (
                WHERE nav_date > target_date
                AND nav_date <= target_date + {{ var('max_start_gap_days') }}
            )
        ) AS start_date,
        MAX(nav_date) FILTER (
            WHERE nav_date >= as_of_date - {{ var('live_within_days') }}
        ) AS end_date
    FROM {{ ref('int_daily_returns') }} AS navs
    INNER JOIN {{ ref('int_fund_eligibility') }} AS funds USING (scheme_code)
    CROSS JOIN windows
    WHERE funds.is_live AND navs.nav_date <= windows.as_of_date
    GROUP BY ALL
)

SELECT
    ends.scheme_code,
    ends.years,
    ends.target_date,
    ends.start_date,
    ends.end_date,
    first_nav.day_number AS start_day,
    last_nav.day_number AS end_day,
    first_nav.nav_adj AS start_nav,
    last_nav.nav_adj AS end_nav,
    ends.return_count >= ends.min_returns
        AND ends.start_date IS NOT NULL
        AND ends.end_date IS NOT NULL AS has_enough
FROM ends
LEFT JOIN {{ ref('int_daily_returns') }} AS first_nav
    ON ends.scheme_code = first_nav.scheme_code AND ends.start_date = first_nav.nav_date
LEFT JOIN {{ ref('int_daily_returns') }} AS last_nav
    ON ends.scheme_code = last_nav.scheme_code AND ends.end_date = last_nav.nav_date
