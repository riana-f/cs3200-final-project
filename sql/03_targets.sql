-- 03_targets.sql
-- Owner: Riana
-- Tables: target, mechanism_class, drug_mechanism
-- Depends on: 02_drugs (drug.drug_id)
-- Loads from: data/processed/mechanism_class_map.csv, ChEMBL drug_mechanism/target_dictionary

USE trial_and_error;

-- ============ DDL ============
-- CREATE TABLE ... (nct_id VARCHAR(11) wherever it appears)


-- ============ LOAD ============
-- LOAD DATA LOCAL INFILE 'data/processed/...csv'
--   INTO TABLE ...
--   FIELDS TERMINATED BY ',' ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES;
