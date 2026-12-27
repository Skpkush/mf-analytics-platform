-- NAVs to ignore as bad prices, found by rule or marked by a person.
WITH history AS (
    SELECT nav.scheme_code, nav.nav_date, nav.nav
    FROM {{ ref('stg_amfi__nav_history') }} AS nav
    INNER JOIN {{ ref('int_nav_moved_funds') }} AS moved USING (scheme_code)
),

runs AS (
    {{ bad_price_runs('history', 'scheme_code', 'nav_date', 'nav') }}
),

-- A run belongs to the day it starts, so a decision on that day covers all of it.
by_rule AS (
    SELECT
        runs.fund AS scheme_code,
        runs.price_day AS nav_date,
        CASE WHEN choice.decision IS NULL THEN 'bad_tick_auto' ELSE 'bad_tick_reviewed' END
            AS quality_flag
    FROM runs
    LEFT JOIN {{ ref('stg_reference__nav_break_decisions') }} AS choice
        ON runs.fund = choice.scheme_code AND runs.run_start = choice.nav_date
    WHERE COALESCE(choice.decision, 'bad_tick') = 'bad_tick'
),

positioned AS (
    SELECT
        *,
        ROW_NUMBER() OVER by_day AS position,
        LAG(nav) OVER by_day AS nav_before
    FROM history
    WHERE nav > 0
    WINDOW by_day AS (PARTITION BY scheme_code ORDER BY nav_date)
),

-- Smaller bad prices that only a person marked.
marked AS (
    SELECT positioned.*
    FROM positioned
    INNER JOIN {{ ref('stg_reference__nav_break_decisions') }} AS choice
        USING (scheme_code, nav_date)
    LEFT JOIN by_rule USING (scheme_code, nav_date)
    WHERE choice.decision = 'bad_tick' AND by_rule.quality_flag IS NULL
),

marked_runs AS (
    SELECT
        marked.scheme_code,
        marked.position AS first_position,
        MIN(near.position) FILTER (
            WHERE near.position > marked.position
            AND ABS(near.nav / marked.nav_before - 1) < {{ var('split_tolerance') }}
        ) AS back_position,
        -- The jump back to the right level is also a large move, but its NAV is good.
        COALESCE(BOOL_OR(
            near.position < marked.position - 1
            AND ABS(near.nav / marked.nav - 1) < {{ var('split_tolerance') }}
        ), FALSE) AS is_good_end
    FROM marked
    INNER JOIN positioned AS near
        ON marked.scheme_code = near.scheme_code
        AND near.position BETWEEN marked.position - 1 - {{ var('max_bad_run') }}
            AND marked.position + {{ var('max_bad_run') }}
    GROUP BY marked.scheme_code, marked.position
),

by_person AS (
    SELECT DISTINCT
        positioned.scheme_code,
        positioned.nav_date,
        'bad_tick_reviewed' AS quality_flag
    FROM positioned
    INNER JOIN marked_runs
        ON positioned.scheme_code = marked_runs.scheme_code
        AND positioned.position >= marked_runs.first_position
        AND positioned.position < marked_runs.back_position
    WHERE NOT marked_runs.is_good_end
)

SELECT * FROM by_person
UNION ALL
SELECT by_rule.*
FROM by_rule
ANTI JOIN by_person USING (scheme_code, nav_date)
