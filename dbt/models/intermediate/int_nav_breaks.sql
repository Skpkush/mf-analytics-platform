-- Every large move left after bad prices are removed, with the action taken.
WITH history AS (
    SELECT nav.scheme_code, nav.scheme_name, nav.amc, nav.nav_date, nav.nav
    FROM {{ ref('stg_amfi__nav_history') }} AS nav
    INNER JOIN {{ ref('int_nav_moved_funds') }} AS moved USING (scheme_code)
    ANTI JOIN {{ ref('int_nav_bad_prices') }} AS bad USING (scheme_code, nav_date)
    WHERE nav.nav > 0
),

file_end AS (
    SELECT MAX(nav_date) AS last_date
    FROM {{ ref('stg_amfi__nav_history') }}
    WHERE nav > 0
),

around AS (
    SELECT
        *,
        LAG(nav) OVER by_day AS nav_before,
        nav / LAG(nav) OVER by_day AS ratio,
        MAX(nav_date) OVER (PARTITION BY scheme_code) AS last_nav_date,
        COUNT(*) OVER later AS later_count,
        MIN(nav) OVER later AS later_min,
        MAX(nav) OVER later AS later_max,
        -- NAVs before the previous one, to spot a jump back to an old level.
        LIST(nav) OVER (
            PARTITION BY scheme_code ORDER BY nav_date
            ROWS BETWEEN {{ var('hold_days') + 1 }} PRECEDING AND 2 PRECEDING
        ) AS earlier_navs
    FROM history
    WINDOW
        by_day AS (PARTITION BY scheme_code ORDER BY nav_date),
        later AS (
            PARTITION BY scheme_code ORDER BY nav_date
            ROWS BETWEEN 1 FOLLOWING AND {{ var('hold_days') }} FOLLOWING
        )
),

moves AS (
    SELECT
        around.*,
        CASE
            WHEN nav > nav_before AND later_min <= SQRT(nav_before * nav) THEN 'no'
            WHEN nav <= nav_before AND later_max >= SQRT(nav_before * nav) THEN 'no'
            WHEN later_count = {{ var('hold_days') }} THEN 'yes'
            WHEN last_nav_date >= file_end.last_date - {{ var('live_within_days') }}
                THEN 'too early'
            ELSE 'fund history ends'
        END AS held_new_level,
        LEN(LIST_FILTER(
            COALESCE(earlier_navs, []),
            LAMBDA old: ABS(old / nav - 1) < {{ var('split_tolerance') }}
        )) > 0 AS returns_to_earlier_level
    FROM around
    CROSS JOIN file_end
    WHERE ABS(ratio - 1) > {{ var('break_threshold') }}
),

split_factors (label, factor) AS (
    VALUES
    {%- for size in var('split_sizes') %}
        ('1/{{ size }}', 1.0::DOUBLE / {{ size }}),
        ('{{ size }}', {{ size }}::DOUBLE){{ "," if not loop.last }}
    {%- endfor %}
),

nearest AS (
    SELECT
        moves.*,
        split_factors.label AS nearest_split,
        split_factors.factor AS nearest_factor,
        ABS(ratio / factor - 1) AS distance_from_factor
    FROM moves
    CROSS JOIN split_factors
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY scheme_code, nav_date ORDER BY ABS(LN(ratio / factor))
    ) = 1
),

judged AS (
    SELECT
        nearest.*,
        choice.decision,
        distance_from_factor <= {{ var('split_tolerance') }}
            AND held_new_level = 'yes'
            AND NOT returns_to_earlier_level AS looks_like_split,
        -- A real 50% fall looks the same as a 2-for-1 split, so a person must decide.
        looks_like_split
            AND nearest_split NOT IN ('2', '1/2')
            AND choice.decision IS NULL AS is_automatic
    FROM nearest
    LEFT JOIN {{ ref('stg_reference__nav_break_decisions') }} AS choice
        USING (scheme_code, nav_date)
)

SELECT
    scheme_code,
    scheme_name,
    amc,
    nav_date,
    nav_before,
    nav AS nav_after,
    ratio,
    nearest_split,
    distance_from_factor,
    held_new_level,
    returns_to_earlier_level,
    looks_like_split,
    CASE WHEN is_automatic OR decision = 'split' THEN nearest_factor END AS split_factor,
    CASE
        WHEN decision IS NOT NULL THEN decision || '_reviewed'
        WHEN is_automatic THEN 'split_auto'
        ELSE 'needs_review'
    END AS action
FROM judged
