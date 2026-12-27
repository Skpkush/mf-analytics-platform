-- Funds that can be compared, plus the indexes. The yearly tables use only these.
SELECT labels.scheme_code, labels.fund_key
FROM {{ ref('int_fund_labels') }} AS labels
INNER JOIN {{ ref('int_fund_list') }} AS funds USING (scheme_code)
INNER JOIN {{ ref('int_fund_eligibility') }} AS eligibility USING (scheme_code)
WHERE eligibility.is_metric_eligible OR funds.source = 'yahoo_benchmark'
