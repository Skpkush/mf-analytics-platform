-- What each approach returned in the year after each start date.
{%- set approaches = [
    ('shortlist', 'This shortlist'),
    ('peer', 'Similar funds'),
    ('chaser', "Top 5 by last year''s return"),
    ('random', 'Random valid baskets'),
] %}
{%- for column, label in approaches %}
SELECT
    CAST(window_start AS TIMESTAMP) AS window_start,
    {{ date_key('window_start') }} AS date_key,
    '{{ label }}' AS approach,
    CAST({{ loop.index }} AS BIGINT) AS approach_order,
    {{ column }}_return AS return_1y,
    {{ column }}_drawdown AS max_drawdown
FROM {{ ref('stg_shortlist__walk_forward') }}
{{ "UNION ALL" if not loop.last }}
{%- endfor %}
