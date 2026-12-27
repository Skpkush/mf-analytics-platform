{# Turn a date into a YYYYMMDD whole number. #}
{% macro date_key(column) -%}
    CAST(STRFTIME({{ column }}, '%Y%m%d') AS INTEGER)
{%- endmacro %}
