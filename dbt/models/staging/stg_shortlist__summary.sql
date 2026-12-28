-- The parts of the shortlist summary that the final tables use, as one row.
SELECT
    CAST(json ->> '$.as_of' AS DATE) AS as_of_date,
    CAST(json -> '$.funnel' AS MAP(VARCHAR, BIGINT)) AS funnel,
    CAST(json -> '$.weight_sensitivity.appearance_rate' AS MAP(VARCHAR, DOUBLE)) AS appearance_rate
FROM {{ source('shortlist', 'summary') }}
