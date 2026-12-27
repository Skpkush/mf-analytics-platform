{#
  Write dbt's results to the files that the app, Power BI and the shortlist read.
  Run it only after a build without errors, from the dbt folder:

      dbt run-operation publish --profiles-dir . --args "{folder: ../data}"

  marts/       the 13 final tables
  processed/   nav_adjusted.parquet, read by moderate_risk_shortlist.py
  snapshots/   the category history, put back by restore_snapshot in a new database
#}
{% macro publish(folder) %}
    {%- for node in graph.nodes.values() | sort(attribute='name')
        if node.resource_type == 'model' and node.schema == 'marts' -%}
        {% do write_parquet(
            'SELECT * FROM marts.' ~ node.name ~ ' ORDER BY ' ~ node.config.meta.publish_order,
            folder ~ '/marts/' ~ node.name
        ) %}
    {%- endfor -%}
    {% do write_parquet(
        'SELECT scheme_code, CAST(nav_date AS TIMESTAMP) AS date, nav_raw, nav_adj, '
        ~ 'adjustment_factor, quality_flag FROM intermediate.int_nav_adjusted '
        ~ 'ORDER BY scheme_code, nav_date',
        folder ~ '/processed/nav_adjusted'
    ) %}
    {% do save_snapshot('snap_fund_category', folder) %}
{% endmacro %}

{% macro save_snapshot(name, folder) %}
    {% do write_parquet(
        'SELECT * FROM snapshots.' ~ name ~ ' ORDER BY scheme_code, dbt_valid_from',
        folder ~ '/snapshots/' ~ name
    ) %}
{% endmacro %}

{% macro write_parquet(query, path) %}
    {% do run_query(
        'COPY (' ~ query ~ ") TO '" ~ path ~ ".parquet' (FORMAT parquet, COMPRESSION zstd)"
    ) %}
    {% do log('Wrote ' ~ path ~ '.parquet', info=true) %}
{% endmacro %}
