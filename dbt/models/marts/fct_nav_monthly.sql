-- Each fund's last adjusted NAV of every month. nav_date is the day the NAV belongs to.
SELECT
    labels.fund_key,
    {{ date_key('LAST_DAY(navs.nav_date)') }} AS date_key,
    CAST(LAST_DAY(navs.nav_date) AS TIMESTAMP) AS month_end_date,
    CAST(navs.nav_date AS TIMESTAMP) AS nav_date,
    navs.nav_adj
FROM {{ ref('int_fund_navs') }} AS navs
INNER JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
CROSS JOIN {{ ref('int_as_of_date') }} AS as_of
WHERE navs.nav_adj IS NOT NULL AND navs.nav_date <= as_of.as_of_date
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY navs.scheme_code, LAST_DAY(navs.nav_date) ORDER BY navs.nav_date DESC
) = 1
