-- Each fund's return in each calendar year. A year needs a price at the end of the year
-- before, so a fund's first part-year is left out. The last year ends at the newest price.
WITH prices AS (
    SELECT monthly.*
    FROM {{ ref('fct_nav_monthly') }} AS monthly
    INNER JOIN {{ ref('int_comparable_funds') }} AS usable USING (fund_key)
),

newest AS (
    SELECT MAX(month_end_date) AS last_month FROM prices
),

year_ends AS (
    SELECT fund_key, YEAR(month_end_date) AS year, month_end_date, nav_adj
    FROM prices
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY fund_key, YEAR(month_end_date) ORDER BY month_end_date DESC
    ) = 1
),

compared AS (
    SELECT
        *,
        LAG(nav_adj) OVER by_year AS nav_before,
        LAG(month_end_date) OVER by_year AS month_before
    FROM year_ends
    WINDOW by_year AS (PARTITION BY fund_key ORDER BY year)
)

SELECT
    fund_key,
    CAST(year AS INTEGER) AS year,
    CASE
        WHEN year = YEAR(last_month) AND MONTH(last_month) <> 12
            THEN STRFTIME(last_month, '%Y to %b')
        ELSE CAST(year AS VARCHAR)
    END AS year_label,
    nav_adj / nav_before - 1 AS year_return
FROM compared
CROSS JOIN newest
WHERE YEAR(month_before) = year - 1
    AND MONTH(month_before) = 12
    AND (MONTH(month_end_date) = 12 OR month_end_date = last_month)
