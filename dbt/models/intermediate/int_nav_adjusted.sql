{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key=['scheme_code', 'nav_date'],
    on_schema_change='fail'
) }}

-- Every NAV, made comparable over time. A split multiplies all earlier NAVs of the
-- fund by its factor, so the latest NAV never changes. Bad prices get no nav_adj.
--
-- A normal new day only adds rows. A new split changes old rows, so any fund whose
-- marks or raw NAVs changed is rebuilt from its first day.
WITH history AS (
    SELECT scheme_code, nav_date, nav
    FROM {{ ref('stg_amfi__nav_history') }}
),

large_moves AS (
    SELECT scheme_code, nav_date, quality_flag, CAST(NULL AS DOUBLE) AS split_factor
    FROM {{ ref('int_nav_bad_prices') }}
    UNION ALL
    SELECT scheme_code, nav_date, action AS quality_flag, split_factor
    FROM {{ ref('int_nav_breaks') }}
),

-- Top returns were reviewed too, and those days may have no large move.
marks AS (
    SELECT * FROM large_moves
    UNION ALL
    SELECT scheme_code, nav_date, decision || '_reviewed', NULL
    FROM {{ ref('stg_reference__nav_break_decisions') }}
    ANTI JOIN large_moves USING (scheme_code, nav_date)
    WHERE decision <> 'bad_tick'
),

{% if is_incremental() %}
stored_marks AS (
    SELECT scheme_code, nav_date, quality_flag, split_factor
    FROM {{ this }}
    WHERE quality_flag NOT IN ('ok', 'no_nav')
),

stored_ends AS (
    SELECT scheme_code, MAX(nav_date) AS last_date
    FROM {{ this }}
    GROUP BY scheme_code
),

funds_to_rebuild AS (
    SELECT scheme_code FROM (SELECT * FROM marks EXCEPT SELECT * FROM stored_marks)
    UNION
    SELECT scheme_code FROM (SELECT * FROM stored_marks EXCEPT SELECT * FROM marks)
    UNION
    -- AMFI corrected an old NAV, or sent one late.
    SELECT history.scheme_code
    FROM history
    INNER JOIN stored_ends USING (scheme_code)
    LEFT JOIN {{ this }} AS stored USING (scheme_code, nav_date)
    WHERE history.nav_date <= stored_ends.last_date
        AND history.nav IS DISTINCT FROM stored.nav_raw
),

rows_to_write AS (
    SELECT history.*
    FROM history
    LEFT JOIN stored_ends USING (scheme_code)
    LEFT JOIN funds_to_rebuild AS rebuild ON history.scheme_code = rebuild.scheme_code
    WHERE rebuild.scheme_code IS NOT NULL
        OR stored_ends.last_date IS NULL
        OR history.nav_date > stored_ends.last_date
),
{% else %}
rows_to_write AS (
    SELECT * FROM history
),
{% endif %}

factored AS (
    SELECT
        rows_to_write.scheme_code,
        rows_to_write.nav_date,
        rows_to_write.nav AS nav_raw,
        marks.split_factor,
        COALESCE(PRODUCT(marks.split_factor) OVER (
            PARTITION BY rows_to_write.scheme_code ORDER BY rows_to_write.nav_date
            ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING
        ), 1) AS adjustment_factor,
        CASE
            WHEN rows_to_write.nav > 0 THEN COALESCE(marks.quality_flag, 'ok')
            ELSE 'no_nav'
        END AS quality_flag
    FROM rows_to_write
    LEFT JOIN marks USING (scheme_code, nav_date)
)

SELECT
    scheme_code,
    nav_date,
    nav_raw,
    CASE
        WHEN quality_flag NOT IN ('no_nav', 'bad_tick_auto', 'bad_tick_reviewed')
            THEN nav_raw * adjustment_factor
    END AS nav_adj,
    adjustment_factor,
    split_factor,
    quality_flag
FROM factored
