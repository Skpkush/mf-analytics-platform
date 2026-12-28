-- A person's decisions on NAV moves. Rows without a decision are left out.
SELECT
    row_id,
    SPLIT_PART(row_id, '_', 1) AS scheme_code,
    CAST(STRPTIME(SPLIT_PART(row_id, '_', 2), '%Y%m%d') AS DATE) AS nav_date,
    LOWER(TRIM(decision)) AS decision
FROM {{ ref('nav_break_decisions') }}
WHERE COALESCE(TRIM(decision), '') <> ''
