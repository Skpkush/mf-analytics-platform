-- A decision that can't be applied must stop the build, as it does in adjust_nav.py.
WITH choices AS (
    SELECT choice.*, nav.nav, breaks.action, breaks.distance_from_factor, bad.quality_flag
    FROM {{ ref('stg_reference__nav_break_decisions') }} AS choice
    LEFT JOIN {{ ref('stg_amfi__nav_history') }} AS nav USING (scheme_code, nav_date)
    LEFT JOIN {{ ref('int_nav_breaks') }} AS breaks USING (scheme_code, nav_date)
    LEFT JOIN {{ ref('int_nav_bad_prices') }} AS bad USING (scheme_code, nav_date)
)

SELECT row_id, 'no NAV on this date' AS problem
FROM choices
WHERE nav IS NULL
UNION ALL
SELECT row_id, 'marked split, but there is no large move'
FROM choices
-- A day inside a bad price run, or without a NAV, is ignored whatever its decision says.
WHERE decision = 'split' AND action IS NULL AND quality_flag IS NULL AND nav > 0
UNION ALL
SELECT row_id, 'marked split, but not near any split factor'
FROM choices
WHERE decision = 'split' AND distance_from_factor > {{ var('split_tolerance') }}
