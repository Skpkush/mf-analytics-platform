{#- One row for each combination of these columns. -#}
{% test unique_together(model, columns) %}
SELECT {{ columns | join(', ') }}, COUNT(*) AS row_count
FROM {{ model }}
GROUP BY {{ columns | join(', ') }}
HAVING COUNT(*) > 1
{% endtest %}
