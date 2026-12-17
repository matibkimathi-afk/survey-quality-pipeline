-- Staging model: one row per submission, typed and with derived fields.
-- SurveyCTO exports timestamps as text like "Nov 02, 2026 09:25:02 AM".
CREATE OR REPLACE TABLE stg_submissions AS
SELECT
    KEY                                                    AS submission_key,
    strptime(SubmissionDate, '%b %d, %Y %I:%M:%S %p')      AS submitted_at,
    strptime(starttime,      '%b %d, %Y %I:%M:%S %p')      AS started_at,
    CAST(strptime(starttime, '%b %d, %Y %I:%M:%S %p') AS DATE) AS interview_date,
    enumerator_id,
    county,
    CAST(ea_id AS VARCHAR)                                 AS ea_id,
    hh_id,
    CAST(disposition AS INTEGER)                           AS disposition,
    CASE CAST(disposition AS INTEGER)
        WHEN 1 THEN 'complete' WHEN 2 THEN 'partial' WHEN 3 THEN 'refusal'
        WHEN 4 THEN 'non-contact' WHEN 5 THEN 'ineligible (vacant)' END AS disposition_label,
    duration_sec / 60.0                                    AS duration_min,
    gps_latitude, gps_longitude, gps_accuracy,
    -- straight-lining: every item in the satisfaction grid has the same answer
    CASE WHEN disposition = 1
         THEN (sat_1 = sat_2 AND sat_2 = sat_3 AND sat_3 = sat_4 AND sat_4 = sat_5 AND sat_5 = sat_6)
    END                                                    AS straightlined,
    ROW_NUMBER() OVER (PARTITION BY hh_id ORDER BY strptime(SubmissionDate, '%b %d, %Y %I:%M:%S %p') DESC) AS submission_rank
FROM read_csv_auto('{raw_csv}', header = true, all_varchar = false,
                   types = {'ea_id': 'VARCHAR', 'hh_id': 'VARCHAR'});
