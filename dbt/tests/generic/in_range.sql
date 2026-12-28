{#- Values must lie between two limits. Empty values pass, but NaN does not. -#}
{% test in_range(model, column_name, min_value=none, max_value=none) %}
SELECT {{ column_name }}
FROM {{ model }}
WHERE ISNAN({{ column_name }})
    {%- if min_value is not none %} OR {{ column_name }} < {{ min_value }}{% endif %}
    {%- if max_value is not none %} OR {{ column_name }} > {{ max_value }}{% endif %}
{% endtest %}
