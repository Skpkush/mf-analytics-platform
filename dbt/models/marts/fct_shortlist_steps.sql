-- How many funds were left after each screening step.
SELECT
    CAST(steps.step_order AS BIGINT) AS step_order,
    steps.step,
    summary.funnel[steps.summary_key] AS funds_left
FROM {{ ref('stg_shortlist__summary') }} AS summary
CROSS JOIN (
    VALUES
        (1, 'direct_growth_schemes', 'In suitable categories'),
        (2, 'full_3y_history', 'With 3 clean years'),
        (3, 'passed_risk_gate', 'Passed the risk limits'),
        (4, 'shortlisted', 'Shortlisted')
) AS steps (step_order, summary_key, step)
