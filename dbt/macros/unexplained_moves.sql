{#
  Large one-day moves in the adjusted NAVs that nobody has explained. A move is explained
  when a person decided about it, or when it is a clear split that was fixed.
#}
{% macro unexplained_moves() %}
WITH moves AS (
    SELECT
        scheme_code,
        nav_date,
        nav_adj / LAG(nav_adj) OVER (PARTITION BY scheme_code ORDER BY nav_date) - 1 AS move
    FROM {{ ref('int_nav_adjusted') }}
    WHERE nav_adj > 0
)

SELECT moves.*, breaks.action
FROM moves
LEFT JOIN {{ ref('int_nav_breaks') }} AS breaks USING (scheme_code, nav_date)
WHERE ABS(moves.move) > {{ var('break_threshold') }}
    AND COALESCE(breaks.action, '') NOT IN ('real_reviewed', 'exclude_reviewed')
{% endmacro %}
