{# Put a snapshot back from its saved file when the database does not have it yet. #}
{% macro restore_snapshot(name) %}
    {%- if execute -%}
        {%- set path = var('data_dir') ~ '/snapshots/' ~ name ~ '.parquet' -%}
        {%- set saved = run_query("SELECT COUNT(*) FROM GLOB('" ~ path ~ "')").columns[0].values()[0] -%}
        {%- set existing = adapter.get_relation(database=target.database, schema='snapshots', identifier=name) -%}
        {%- if saved and existing is none -%}
            {% do run_query('CREATE SCHEMA IF NOT EXISTS snapshots') %}
            {% do run_query('CREATE TABLE snapshots.' ~ name ~ " AS SELECT * FROM '" ~ path ~ "'") %}
            {# dbt listed the tables before this ran, so tell it about the new one. #}
            {% do adapter.cache_added(api.Relation.create(
                database=target.database, schema='snapshots', identifier=name, type='table'
            )) %}
            {% do log('Restored ' ~ name ~ ' from ' ~ path, info=true) %}
        {%- endif -%}
    {%- endif -%}
{% endmacro %}
