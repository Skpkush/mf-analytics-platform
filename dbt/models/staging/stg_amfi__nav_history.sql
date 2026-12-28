-- Every published NAV. AMFI's history file leaves `amc` blank and puts the fund
-- house in `scheme_type`, so that column is renamed here.
SELECT
    scheme_code,
    scheme_name,
    scheme_type AS amc,
    CAST(date AS DATE) AS nav_date,
    nav
FROM {{ source('amfi', 'amfi_nav_history') }}
WHERE filename = {{ newest_file('raw', 'amfi_nav_history') }}
