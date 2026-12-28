-- Each NAV on a trading day, compared with the fund's previous trading-day NAV.
WITH on_calendar AS (
    SELECT navs.scheme_code, navs.nav_date, days.day_number, navs.nav_adj
    FROM {{ ref('int_fund_navs') }} AS navs
    INNER JOIN {{ ref('int_trading_days') }} AS days ON navs.nav_date = days.trading_date
    WHERE navs.nav_adj IS NOT NULL
)

SELECT
    scheme_code,
    nav_date,
    day_number,
    nav_adj,
    nav_adj / LAG(nav_adj) OVER by_day - 1 AS daily_return,
    -- False after a gap, when the return covers more days than the index's return.
    COALESCE(day_number - LAG(day_number) OVER by_day = 1, FALSE) AS follows_trading_day
FROM on_calendar
WINDOW by_day AS (PARTITION BY scheme_code ORDER BY nav_date)
