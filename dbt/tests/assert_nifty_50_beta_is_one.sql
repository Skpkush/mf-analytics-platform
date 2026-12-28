-- Beta measures a fund against the Nifty 50, so the Nifty 50 itself must score exactly 1.
-- A missing index or an empty beta fails too.
SELECT benchmark.beta
FROM (SELECT 1) AS always
LEFT JOIN (
    SELECT metrics.beta
    FROM {{ ref('fct_fund_metrics') }} AS metrics
    INNER JOIN {{ ref('dim_fund') }} AS funds USING (fund_key)
    WHERE funds.scheme_code = '{{ var("benchmark_ticker") }}'
) AS benchmark ON TRUE
WHERE benchmark.beta IS NULL OR ABS(benchmark.beta - 1) > 0.000000001
