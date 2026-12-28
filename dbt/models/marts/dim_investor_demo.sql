-- SYNTHETIC investors.
SELECT
    CAST(LTRIM(investor_id, 'INV') AS BIGINT) AS investor_key,
    investor_id,
    investor_segment AS segment,
    age_group,
    state,
    risk_profile,
    TRUE AS is_synthetic
FROM {{ ref('int_demo_investors') }}
