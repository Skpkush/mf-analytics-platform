-- Every day from 2015 to 2030, with calendar and Indian financial year labels (April to March).
WITH days AS (
    SELECT
        full_date,
        YEAR(full_date) + CASE WHEN MONTH(full_date) >= 4 THEN 1 ELSE 0 END AS fy_end,
        (MONTH(full_date) + 8) % 12 // 3 + 1 AS fy_quarter
    FROM GENERATE_SERIES(
        TIMESTAMP '2015-01-01', TIMESTAMP '2030-12-31', INTERVAL 1 DAY
    ) AS series (full_date)
)

SELECT
    {{ date_key('full_date') }} AS date_key,
    full_date,
    CAST(DATE_TRUNC('month', full_date) AS TIMESTAMP) AS month_start,
    STRFTIME(full_date, '%b %Y') AS month_label,
    CAST(YEAR(full_date) AS INTEGER) AS year,
    'FY' || (fy_end - 1) || '-' || RIGHT(CAST(fy_end AS VARCHAR), 2) AS financial_year,
    'Q' || fy_quarter || 'FY' || RIGHT(CAST(fy_end AS VARCHAR), 2) AS financial_quarter
FROM days
