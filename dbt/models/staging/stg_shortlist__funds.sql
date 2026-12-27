-- The five shortlisted funds.
SELECT * FROM {{ source('shortlist', 'shortlist') }}
