-- AMFI's current list, one row per scheme.
SELECT
    scheme_code,
    scheme_name,
    amc,
    -- AMFI sends the apostrophe in "Children's Fund" as three garbled characters.
    REPLACE(scheme_type, CHR(226) || CHR(128) || CHR(153), '''') AS amfi_category,
    CAST(date AS DATE) AS nav_date,
    nav
FROM {{ source('amfi', 'amfi_nav_current') }}
WHERE filename = {{ newest_file('raw', 'amfi_nav_current') }}
