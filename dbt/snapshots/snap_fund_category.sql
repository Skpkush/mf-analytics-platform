{% snapshot snap_fund_category %}
{{ config(
    unique_key='scheme_code',
    strategy='check',
    check_cols=['amfi_category']
) }}

-- Which AMFI category each scheme was in, and from when. History starts with the first run.
SELECT scheme_code, scheme_name, amfi_category
FROM {{ ref('stg_amfi__schemes') }}

{% endsnapshot %}
