-- 02_drugs.sql
-- Owner: Samantha
-- Tables: drug, drug_alias, trial_drug
-- Depends on: 01_trials (trial.nct_id)
-- Loads from: data/processed/drug_matches_auto.csv, data/processed/drug_matches_manual.csv

USE trial_and_error;

-- ============ DDL ============
-- CREATE TABLE ... (nct_id VARCHAR(11) wherever it appears)


-- ============ LOAD ============
-- LOAD DATA LOCAL INFILE 'data/processed/...csv'
--   INTO TABLE ...
--   FIELDS TERMINATED BY ',' ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES;
