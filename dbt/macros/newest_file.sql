{#
  Return the newest file behind a source, for use in WHERE filename = ...

  File names end in _YYYYMMDD.parquet, so the last one in name order is the newest.
  Older files stay in data/raw, because raw files are never overwritten.
#}
{% macro newest_file(folder, name) -%}
    (SELECT MAX(file) FROM GLOB('{{ var("data_dir") }}/{{ folder }}/{{ name }}_*.parquet'))
{%- endmacro %}
