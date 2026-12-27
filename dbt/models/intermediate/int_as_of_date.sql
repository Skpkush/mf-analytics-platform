{{ config(materialized='view') }}

-- The day every metric is measured on: the last trading day that also has NAVs.
SELECT LEAST(
    (SELECT MAX(trading_date) FROM {{ ref('int_trading_days') }}),
    (SELECT MAX(nav_date) FROM {{ ref('int_fund_navs') }})
) AS as_of_date
