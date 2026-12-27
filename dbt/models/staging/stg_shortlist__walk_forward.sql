-- One row per walk-forward window, with one column per approach and measure.
SELECT * EXCLUDE (formation), CAST(formation AS DATE) AS window_start
FROM {{ source('shortlist', 'walk_forward') }}
