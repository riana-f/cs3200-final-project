-- queries.sql
-- Final query set. Assembled by Riana.
-- For each query: a comment with (1) the question in plain English,
-- (2) whose tables it uses, (3) what the result shows.
--
-- DRAFT: holds every candidate query. The group picks the final 5-6;
-- delete the rest and renumber. Imaging/diagnostic agents are excluded
-- everywhere with drug.is_diagnostic. Requires 05_stored_programs.sql
-- (phase_num function, get_drug_history procedure).

USE trial_and_error;

-- Q1: Why do Alzheimer's drug trials stop early?
--     Counts stopped trials (terminated, withdrawn, or suspended) in each
--     stop-reason category, limited to trials that tested at least one drug
--     or biological.
-- Tables: trial, stop_reason_category (Michelle); trial_drug (Samantha)
-- Shows: one row per stop-reason category with its number of trials,
--        most common reason first.
SELECT src.category_name,
       COUNT(*) AS n_trials
FROM trial t
JOIN stop_reason_category src ON t.stop_category_id = src.category_id
WHERE t.nct_id IN (SELECT td.nct_id
                   FROM trial_drug td)
GROUP BY src.category_name
ORDER BY n_trials DESC;


-- Q2: Which drugs were repeatedly stopped for safety or lack of efficacy?
--     Drugs with 2+ trials that stopped for one of those two reasons: the
--     "repeatedly failed" candidates.
-- Tables: trial, stop_reason_category (Michelle); drug, trial_drug (Samantha)
-- Shows: one row per drug with its number of safety/efficacy stops,
--        most stops first.
SELECT d.drug_name,
       d.chembl_id,
       COUNT(DISTINCT t.nct_id) AS n_failed_trials
FROM drug d
JOIN trial_drug td ON td.drug_id = d.drug_id
JOIN trial t       ON t.nct_id   = td.nct_id
WHERE d.is_diagnostic = FALSE
  AND t.stop_category_id IN (SELECT src.category_id
                             FROM stop_reason_category src
                             WHERE src.category_name IN ('Safety', 'Lack of efficacy'))
GROUP BY d.drug_id, d.drug_name, d.chembl_id
HAVING COUNT(DISTINCT t.nct_id) >= 2
ORDER BY n_failed_trials DESC, d.drug_name;


-- Q3: Which Alzheimer's drugs progressed from Phase 1 to Phase 3?
--     A drug counts if it has at least one Phase 1 (or 1/2) trial and at
--     least one Phase 3+ trial.
-- Tables: drug, trial_drug (Samantha); trial (Michelle); phase_num() function
-- Shows: one row per drug with the first Phase 1 and first Phase 3 start
--        years and the years between them, earliest first.
SELECT d.drug_name,
       d.chembl_id,
       COUNT(DISTINCT td.nct_id)                                          AS n_trials,
       MIN(CASE WHEN phase_num(t.phase) <= 1.5 THEN YEAR(t.start_date) END) AS first_phase1_year,
       MIN(CASE WHEN phase_num(t.phase) >= 3   THEN YEAR(t.start_date) END) AS first_phase3_year,
       MIN(CASE WHEN phase_num(t.phase) >= 3   THEN YEAR(t.start_date) END)
     - MIN(CASE WHEN phase_num(t.phase) <= 1.5 THEN YEAR(t.start_date) END) AS years_to_phase3
FROM drug d
JOIN trial_drug td ON td.drug_id = d.drug_id
JOIN trial t       ON t.nct_id   = td.nct_id
WHERE d.is_diagnostic = FALSE
GROUP BY d.drug_id, d.drug_name, d.chembl_id
HAVING MIN(phase_num(t.phase)) <= 1.5
   AND MAX(phase_num(t.phase)) >= 3
ORDER BY first_phase1_year, d.drug_name;


-- Q4: Which drugs were tested repeatedly but never got past Phase 2?
--     Drugs in 3+ trials whose highest phase is 2: the "stalled" candidates.
--     (Overlaps with Q2; the group may keep only one.)
-- Tables: drug, trial_drug (Samantha); trial (Michelle); phase_num() function
-- Shows: one row per drug with its trial count, terminations, and first and
--        latest trial years, most-tested first.
SELECT d.drug_name,
       d.chembl_id,
       COUNT(DISTINCT td.nct_id)               AS n_trials,
       MAX(phase_num(t.phase))                 AS highest_phase,
       SUM(UPPER(t.overall_status) = 'TERMINATED') AS n_terminated,
       MIN(YEAR(t.start_date))                 AS first_trial_year,
       MAX(YEAR(t.start_date))                 AS latest_trial_year
FROM drug d
JOIN trial_drug td ON td.drug_id = d.drug_id
JOIN trial t       ON t.nct_id   = td.nct_id
WHERE d.is_diagnostic = FALSE
GROUP BY d.drug_id, d.drug_name, d.chembl_id
HAVING COUNT(DISTINCT td.nct_id) >= 3
   AND MAX(phase_num(t.phase)) <= 2
ORDER BY n_trials DESC, d.drug_name;


-- Q5: Which kinds of Alzheimer's drugs fail most often?
--     Among finished trials (completed or terminated), the percent terminated
--     early for each mechanism class. Running trials are left out, since they
--     can't have been terminated yet. A trial testing drugs from two classes
--     counts once in each. Classes with fewer than 5 finished trials are hidden.
-- Tables: trial (Michelle); drug, trial_drug (Samantha);
--         drug_mechanism, mechanism_class (Riana)
-- Shows: one row per mechanism class with its termination rate, highest
--        first, next to the rate across ALL finished trials for comparison.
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


-- Q6: Which biological targets have been tested the most?
--     The 10 targets with the most Alzheimer's trials. Combined phases like
--     "Phase 2/Phase 3" count as the higher one; trials with no phase are
--     ignored for highest_phase.
-- Tables: trial (Michelle); drug, trial_drug (Samantha);
--         target, drug_mechanism (Riana)
-- Shows: one row per target with its number of trials and distinct drugs,
--        and the highest phase any of its trials reached.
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



-- Q7: Which organizations lead the most Alzheimer's clinical trials?
-- Tables: sponsor, trial_sponsor (Sara)
-- Shows: Lead sponsors ranked by number of distinct trials.

SELECT s.sponsor_name,
       s.agency_class,
       COUNT(DISTINCT ts.nct_id) AS total_trials
FROM sponsor s
JOIN trial_sponsor ts
    ON s.sponsor_id = ts.sponsor_id
WHERE UPPER(ts.lead_or_collaborator) = 'LEAD'
GROUP BY s.sponsor_id, s.sponsor_name, s.agency_class
ORDER BY total_trials DESC;


-- Q8: Which countries host the most Alzheimer's clinical trials?
-- Tables: site, trial_site (Sara)
-- Shows: Countries ranked by distinct trials and research sites.

SELECT s.country,
       COUNT(DISTINCT ts.nct_id) AS total_trials,
       COUNT(DISTINCT s.site_id) AS total_sites
FROM site s
JOIN trial_site ts
    ON s.site_id = ts.site_id
WHERE s.country IS NOT NULL
GROUP BY s.country
ORDER BY total_trials DESC;



-- Stored procedure demo: one drug, many names, same history.
--     get_drug_history() looks a drug up by any of its names in drug_alias.
-- Tables: drug, drug_alias, trial_drug (Samantha); trial (Michelle)
-- Shows: both calls return the same rows, one per donanemab trial.
CALL get_drug_history('LY3002813');   -- company code
CALL get_drug_history('donanemab');   -- generic name

-- Function demo: termination rate for every mechanism class.
SELECT class_name, termination_rate(class_name) AS pct_terminated
FROM mechanism_class
ORDER BY pct_terminated DESC;
