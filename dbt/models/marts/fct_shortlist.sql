-- The five shortlisted funds, picked by the Python screen. It looks back 756 trading days,
-- so its figures differ a little from the 3-calendar-year ones in fct_fund_metrics.
SELECT
    labels.fund_key,
    CAST({{ date_key('summary.as_of_date') }} AS BIGINT) AS as_of_date_key,
    picks.rank,
    labels.short_name AS fund_label,
    picks.category,
    CASE picks.category
        WHEN 'Conservative Hybrid' THEN 'Stabiliser'
        WHEN 'Equity Savings' THEN 'Stabiliser'
        WHEN 'Multi Asset' THEN 'Diversifier'
        WHEN 'Balanced Advantage' THEN 'Equity flex'
        WHEN 'Corporate Bond' THEN 'Debt anchor'
        WHEN 'Banking & PSU' THEN 'Debt anchor'
        WHEN 'Short Duration' THEN 'Debt anchor'
    END AS role,
    picks.score,
    picks.cagr AS cagr_756d,
    picks.volatility AS volatility_756d,
    picks.max_drawdown AS max_drawdown_756d,
    picks.beta AS beta_756d,
    picks.sortino AS sortino_756d,
    picks.downside_capture,
    picks.consistency,
    summary.appearance_rate[picks.scheme_code] AS weight_test_rate
FROM {{ ref('stg_shortlist__funds') }} AS picks
CROSS JOIN {{ ref('stg_shortlist__summary') }} AS summary
LEFT JOIN {{ ref('int_fund_labels') }} AS labels USING (scheme_code)
