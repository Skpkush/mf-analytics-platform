-- Every column that Power BI and the app can read needs a description.
{%- set missing = [] -%}
{%- if execute -%}
    {%- for node in graph.nodes.values() if node.resource_type == 'model' and node.schema == 'marts' -%}
        {%- for column in node.columns.values() if not column.description -%}
            {%- do missing.append(node.name ~ '.' ~ column.name) -%}
        {%- endfor -%}
    {%- endfor -%}
{%- endif %}
SELECT column_name
FROM (SELECT UNNEST(CAST({{ missing }} AS VARCHAR[])) AS column_name)
