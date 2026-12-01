-- 04_sponsors_sites.sql
-- Owner: Sara
-- Tables: sponsor, trial_sponsor, site, trial_site
-- Depends on: 01_trials (trial.nct_id)
-- Loads from: data/processed/sponsors_clean.csv, data/processed/sites_dedup.csv

USE trial_and_error;

-- ============ DDL ============
-- CREATE TABLE ... (nct_id VARCHAR(11) wherever it appears)


-- ============ LOAD ============
-- LOAD DATA LOCAL INFILE 'data/processed/...csv'
--   INTO TABLE ...
--   FIELDS TERMINATED BY ',' ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES;
