-- A fund with an unexplained move above 20% must never reach the comparisons.
SELECT unexplained.*
FROM ({{ unexplained_moves() }}) AS unexplained
INNER JOIN {{ ref('int_fund_eligibility') }} AS funds USING (scheme_code)
WHERE funds.is_metric_eligible
