-- Each Direct plan matched to the Regular plan of the same fund. Both hold the same
-- portfolio, so the gap is mostly the distributor's commission. A name that matches
-- more than once on either side is left out.
WITH plans AS (
    SELECT
        funds.fund_key,
        funds.plan_group,
        funds.amc_name,
        funds.sub_category,
        REGEXP_REPLACE(LOWER(funds.base_fund_name), '[^a-z0-9]', '', 'g') AS match_name,
        metrics.cagr_1y,
        metrics.cagr_3y,
        metrics.cagr_5y
    FROM {{ ref('dim_fund') }} AS funds
    INNER JOIN {{ ref('fct_fund_metrics') }} AS metrics USING (fund_key)
    WHERE metrics.is_metric_eligible
    QUALIFY COUNT(*) OVER (
        PARTITION BY funds.plan_group, match_name, funds.amc_name, funds.sub_category
    ) = 1
)

SELECT
    direct.fund_key,
    regular.fund_key AS regular_fund_key,
    direct.cagr_1y - regular.cagr_1y AS gap_1y,
    direct.cagr_3y - regular.cagr_3y AS gap_3y,
    direct.cagr_5y - regular.cagr_5y AS gap_5y
FROM plans AS direct
INNER JOIN plans AS regular
    ON direct.match_name = regular.match_name
    AND direct.amc_name = regular.amc_name
    AND direct.sub_category IS NOT DISTINCT FROM regular.sub_category
WHERE direct.plan_group = 'Direct' AND regular.plan_group = 'Regular'
