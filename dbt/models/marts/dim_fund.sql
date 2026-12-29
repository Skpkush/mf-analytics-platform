-- Every AMFI scheme, Yahoo ETF and index, with its labels.
SELECT
    labels.fund_key,
    labels.scheme_code,
    funds.scheme_name AS fund_name,
    labels.base_fund_name,
    labels.fund_label,
    labels.amc_name,
    labels.amc_short_name,
    labels.asset_group,
    labels.asset_class,
    labels.sub_category,
    labels.sector,
    labels.plan_type,
    labels.plan_group,
    labels.option_type,
    funds.source,
    funds.source = 'yahoo_benchmark' AS is_benchmark,
    -- The same rule as the live scheme count in docs/metrics.json.
    funds.source <> 'amfi' OR funds.latest_nav_date >= (
        SELECT MAX(latest_nav_date) FROM {{ ref('int_fund_list') }} WHERE source = 'amfi'
    ) - {{ var('listed_live_days') }} AS is_live
FROM {{ ref('int_fund_list') }} AS funds
INNER JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
