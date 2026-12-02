-- Riana's queries (slice 3: targets and mechanisms)
-- Assumes trial_drug has columns nct_id and drug_id (check sql/02_drugs.sql).
-- Imaging/diagnostic agents are excluded with drug.is_diagnostic so every query
-- in the project filters them the same way.

USE trial_and_error;

-- ---------------------------------------------------------------------------
-- Query A: Which kinds of Alzheimer's drugs fail most often?
-- Among Alzheimer's trials that have finished (completed or terminated), what
-- percent were terminated early, for each mechanism class? Trials still
-- running are left out, since they can't have been terminated yet. A trial
-- testing drugs from two classes counts once in each class. Classes with fewer
-- than 5 finished trials are hidden, since their percentages aren't meaningful.
-- The last column is the termination rate across ALL finished Alzheimer's
-- trials, for comparison.
-- ---------------------------------------------------------------------------
SELECT
    mc.class_name,
    COUNT(DISTINCT t.nct_id) AS finished_trials,
    COUNT(DISTINCT CASE WHEN UPPER(t.overall_status) = 'TERMINATED'
                        THEN t.nct_id END) AS terminated_trials,
    ROUND(100 * COUNT(DISTINCT CASE WHEN UPPER(t.overall_status) = 'TERMINATED'
                                    THEN t.nct_id END)
              / COUNT(DISTINCT t.nct_id), 1) AS pct_terminated,
    (SELECT ROUND(100 * SUM(UPPER(t2.overall_status) = 'TERMINATED') / COUNT(*), 1)
     FROM trial t2
     WHERE UPPER(t2.overall_status) IN ('COMPLETED', 'TERMINATED')
    ) AS pct_terminated_all_trials
FROM trial t
JOIN trial_drug td      ON td.nct_id = t.nct_id
JOIN drug d             ON d.drug_id = td.drug_id
JOIN drug_mechanism dm  ON dm.drug_id = d.drug_id
JOIN mechanism_class mc ON mc.class_id = dm.class_id
WHERE UPPER(t.overall_status) IN ('COMPLETED', 'TERMINATED')
  AND d.is_diagnostic = FALSE
GROUP BY mc.class_name
HAVING COUNT(DISTINCT t.nct_id) >= 5
ORDER BY pct_terminated DESC;


-- ---------------------------------------------------------------------------
-- Query B: Which biological targets have been tested the most?
-- For the 10 targets with the most Alzheimer's trials: how many trials and how
-- many different drugs hit that target, and the highest phase any of those
-- trials reached. Combined phases like "Phase 2/Phase 3" count as the higher
-- one; trials with no phase (e.g. "NA") are ignored for highest_phase.
-- ---------------------------------------------------------------------------
SELECT
    tg.pref_name                 AS target,
    COUNT(DISTINCT td.nct_id)    AS trials,
    COUNT(DISTINCT d.drug_id)    AS drugs,
    MAX(CASE WHEN t.phase LIKE '%4%' THEN 4
             WHEN t.phase LIKE '%3%' THEN 3
             WHEN t.phase LIKE '%2%' THEN 2
             WHEN t.phase LIKE '%1%' THEN 1
        END)                     AS highest_phase
FROM target tg
JOIN drug_mechanism dm ON dm.target_id = tg.target_id
JOIN drug d            ON d.drug_id = dm.drug_id
JOIN trial_drug td     ON td.drug_id = d.drug_id
JOIN trial t           ON t.nct_id = td.nct_id
WHERE d.is_diagnostic = FALSE
GROUP BY tg.target_id, tg.pref_name
ORDER BY trials DESC
LIMIT 10;
