-- Funds with at least one large one-day move. Only these need the slower checks.
WITH moves AS (
    SELECT
        scheme_code,
        nav / LAG(nav) OVER (PARTITION BY scheme_code ORDER BY nav_date) AS ratio
    FROM {{ ref('stg_amfi__nav_history') }}
    WHERE nav > 0
)

SELECT DISTINCT scheme_code
FROM moves
WHERE ABS(ratio - 1) > {{ var('break_threshold') }}
