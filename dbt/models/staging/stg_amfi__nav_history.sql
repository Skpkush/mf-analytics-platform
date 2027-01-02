-- Every published NAV. AMFI's history file leaves `amc` blank and puts the fund
-- house in `scheme_type`, so that column is renamed here.
--
-- Each download adds a file. When two files hold the same day, the newer file wins,
-- as in scripts/ingestion/raw_files.py.
WITH files AS (
    SELECT * FROM {{ source('amfi', 'amfi_nav_history') }}
),

-- The first file is the large one, and it can't replace anything.
later_files AS (
    SELECT scheme_code, date, filename
    FROM files
    WHERE filename > (SELECT MIN(file) FROM GLOB('{{ var("data_dir") }}/raw/amfi_nav_history_*.parquet'))
)

SELECT
    scheme_code,
    scheme_name,
    scheme_type AS amc,
    CAST(date AS DATE) AS nav_date,
    nav
FROM files
WHERE NOT EXISTS (
    SELECT 1
    FROM later_files
    WHERE later_files.scheme_code = files.scheme_code
        AND later_files.date = files.date
        AND later_files.filename > files.filename
)
