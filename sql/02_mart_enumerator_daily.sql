-- Enumerator performance mart: the table a field manager reads every evening.
CREATE OR REPLACE TABLE mart_enumerator_summary AS
SELECT
    enumerator_id,
    COUNT(*)                                                     AS submissions,
    COUNT(*) FILTER (WHERE disposition = 1)                      AS completes,
    ROUND(MEDIAN(duration_min) FILTER (WHERE disposition = 1), 1) AS median_duration_min,
    ROUND(AVG(CASE WHEN duration_min < {min_duration} THEN 1 ELSE 0 END)
          FILTER (WHERE disposition = 1), 3)                     AS share_too_fast,
    ROUND(AVG(CASE WHEN straightlined THEN 1 ELSE 0 END)
          FILTER (WHERE disposition = 1), 3)                     AS share_straightlined,
    ROUND(AVG(CASE WHEN gps_accuracy > {max_accuracy} THEN 1 ELSE 0 END), 3) AS share_poor_gps,
    COUNT(DISTINCT interview_date)                               AS days_worked
FROM stg_submissions
WHERE submission_rank = 1
GROUP BY enumerator_id
ORDER BY enumerator_id;

CREATE OR REPLACE TABLE mart_daily_progress AS
SELECT interview_date, COUNT(*) AS submissions,
       COUNT(*) FILTER (WHERE disposition = 1) AS completes
FROM stg_submissions WHERE submission_rank = 1
GROUP BY interview_date ORDER BY interview_date;
