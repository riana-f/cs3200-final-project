-- 02_drug_queries.sql  (Samantha) -- for Riana to copy into queries.sql
-- Uses: drug, trial_drug (Samantha) + trial (Michelle) + phase_num() function
-- Imaging/scan agents (is_diagnostic) are excluded: they aren't treatments.

USE trial_and_error;

-- Q: Which Alzheimer's drugs progressed from Phase 1 to Phase 3?
-- A drug counts if it has at least one Phase 1 (or 1/2) trial and at least
-- one Phase 3+ trial. Shows how many years passed between the first Phase 1
-- start and the first Phase 3 start.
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


-- Q: Which drugs were tested repeatedly but never got past Phase 2?
-- Drugs in 3+ trials whose highest phase is 2, with how many of those
-- trials were terminated. These are the "stalled" candidates.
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


-- Stored procedure demo: one drug, many names, same history
CALL get_drug_history('LY3002813');   -- company code
CALL get_drug_history('donanemab');   -- generic name
