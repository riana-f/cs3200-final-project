-- 01_trial_queries.sql  (Michelle) -- for Riana to copy into queries.sql
-- Uses: trial, stop_reason_category (Michelle) + drug, trial_drug (Samantha)
USE trial_and_error;

-- Q: Why do Alzheimer's drug trials stop early?
-- Counts stopped trials (terminated, withdrawn, or suspended) in each
-- stop-reason category, limited to trials that tested at least one drug
-- or biological.
SELECT src.category_name,
       COUNT(*) AS n_trials
FROM trial t
JOIN stop_reason_category src ON t.stop_category_id = src.category_id
WHERE t.nct_id IN (SELECT td.nct_id
                   FROM trial_drug td)
GROUP BY src.category_name
ORDER BY n_trials DESC;



-- Q: Which drugs were repeatedly stopped for safety or lack of efficacy?
-- Drugs with 2+ trials that stopped for one of those two reasons: the
-- "repeatedly failed" candidates.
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