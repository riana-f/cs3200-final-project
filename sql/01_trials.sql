-- 01_trials.sql
-- Owner: Michelle
-- Tables: trial, condition, trial_condition, stop_reason_category (optional)
-- Depends on: 00_setup
-- Loads from: data/processed/master_nct_ids.csv, AACT studies/conditions/browse_conditions

USE trial_and_error;

-- ============ DDL ============
-- CREATE TABLE ... (nct_id VARCHAR(11) wherever it appears)


-- ============ LOAD ============
-- LOAD DATA LOCAL INFILE 'data/processed/...csv'
--   INTO TABLE ...
--   FIELDS TERMINATED BY ',' ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES;
