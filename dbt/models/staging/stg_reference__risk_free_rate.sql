-- RBI repo rate changes. Excel in India saves dates as DD-MM-YYYY, so both forms are read.
SELECT
    CAST(COALESCE(
        TRY_STRPTIME(TRIM(effective_date), '%Y-%m-%d'),
        TRY_STRPTIME(TRIM(effective_date), '%d-%m-%Y')
    ) AS DATE) AS effective_date,
    annual_rate
FROM {{ ref('risk_free_rate') }}
