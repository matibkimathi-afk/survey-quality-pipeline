-- Outcome rates by county, following AAPOR Standard Definitions (simplified):
--   RR1 = complete / (complete + partial + refusal + non-contact)
--   RR2 counts partials as responses; REF1 = refusal rate; CON1 = contact rate.
-- Vacant dwellings (code 5) are ineligible and excluded from the denominator.
CREATE OR REPLACE TABLE mart_response_rates AS
WITH d AS (
    SELECT county,
           COUNT(*) FILTER (WHERE disposition = 1) AS I,
           COUNT(*) FILTER (WHERE disposition = 2) AS P,
           COUNT(*) FILTER (WHERE disposition = 3) AS R,
           COUNT(*) FILTER (WHERE disposition = 4) AS NC,
           COUNT(*) FILTER (WHERE disposition = 5) AS inelig
    FROM stg_submissions WHERE submission_rank = 1
    GROUP BY ROLLUP (county)
)
SELECT COALESCE(county, 'ALL COUNTIES') AS county, I AS completes, P AS partials,
       R AS refusals, NC AS non_contacts, inelig AS ineligible,
       ROUND(I / (I + P + R + NC), 3)           AS rr1,
       ROUND((I + P) / (I + P + R + NC), 3)     AS rr2,
       ROUND(R / (I + P + R + NC), 3)           AS ref1,
       ROUND((I + P + R) / (I + P + R + NC), 3) AS con1
FROM d
ORDER BY county = 'ALL COUNTIES', rr1;
