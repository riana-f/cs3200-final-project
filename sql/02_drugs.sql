-- 02_drugs.sql
-- Owner: Samantha
-- Tables: drug, drug_alias, trial_drug
-- Depends on: 01_trials (trial.nct_id)
-- Loads from: data/processed/drug.csv, drug_alias.csv, trial_drug.csv
--             (built by scripts/02_build_drug_tables.py)
--
-- Design notes
--  * drug_id is our own key. chembl_id is a separate, nullable column, so
--    drugs that never matched ChEMBL are kept rather than dropped.
--  * One drug can have many names (brand, generic, salt, company code), and
--    for combination products one name maps to several drugs, so drug_alias
--    is keyed on (alias, drug_id).
--  * trial_drug is loaded through a staging table and only keeps trials that
--    exist in `trial`, so Michelle's inclusion rule automatically filters it.

USE trial_and_error;

-- ============ DDL ============

DROP TABLE IF EXISTS trial_drug;
DROP TABLE IF EXISTS drug_alias;
DROP TABLE IF EXISTS drug;

CREATE TABLE drug (
    drug_id        INT           PRIMARY KEY,
    drug_name      VARCHAR(255)  NOT NULL,
    chembl_id      VARCHAR(20)   NULL UNIQUE,          -- NULL = no ChEMBL match
    match_method   ENUM('exact', 'compact', 'salt', 'manual', 'intervention', 'none')
                                 NOT NULL,             -- how the name was resolved
    is_diagnostic  BOOLEAN       NOT NULL DEFAULT FALSE  -- imaging/scan agent, not a treatment
);

CREATE TABLE drug_alias (
    alias    VARCHAR(255)  NOT NULL,                   -- lowercase name as seen in trials
    drug_id  INT           NOT NULL,
    PRIMARY KEY (alias, drug_id),
    INDEX idx_alias_drug (drug_id),
    CONSTRAINT fk_alias_drug FOREIGN KEY (drug_id)
        REFERENCES drug (drug_id) ON DELETE CASCADE
);

CREATE TABLE trial_drug (
    nct_id             VARCHAR(11)  NOT NULL,
    drug_id            INT          NOT NULL,
    intervention_type  ENUM('DRUG', 'BIOLOGICAL') NOT NULL,
    is_combination     BOOLEAN      NOT NULL DEFAULT FALSE,  -- tested as part of a combo product
    PRIMARY KEY (nct_id, drug_id),
    INDEX idx_trial_drug_drug (drug_id),
    CONSTRAINT fk_td_trial FOREIGN KEY (nct_id)
        REFERENCES trial (nct_id) ON DELETE CASCADE,
    CONSTRAINT fk_td_drug FOREIGN KEY (drug_id)
        REFERENCES drug (drug_id) ON DELETE CASCADE
);

-- ============ LOAD ============

LOAD DATA LOCAL INFILE 'data/processed/drug.csv'
    INTO TABLE drug
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (drug_id, drug_name, @chembl_id, match_method, is_diagnostic)
    SET chembl_id = NULLIF(@chembl_id, '');

LOAD DATA LOCAL INFILE 'data/processed/drug_alias.csv'
    INTO TABLE drug_alias
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (alias, drug_id);

-- Stage first, then keep only trials that are in Michelle's trial table
DROP TEMPORARY TABLE IF EXISTS stg_trial_drug;
CREATE TEMPORARY TABLE stg_trial_drug LIKE trial_drug;   -- LIKE copies columns, not foreign keys

LOAD DATA LOCAL INFILE 'data/processed/trial_drug.csv'
    INTO TABLE stg_trial_drug
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (nct_id, drug_id, intervention_type, is_combination);

INSERT INTO trial_drug (nct_id, drug_id, intervention_type, is_combination)
SELECT s.nct_id, s.drug_id, s.intervention_type, s.is_combination
FROM stg_trial_drug s
JOIN trial t ON t.nct_id = s.nct_id;

DROP TEMPORARY TABLE stg_trial_drug;

-- Quick sanity check printed during build_all.sql
SELECT
    (SELECT COUNT(*) FROM drug)                          AS drugs,
    (SELECT COUNT(*) FROM drug WHERE chembl_id IS NOT NULL) AS drugs_with_chembl,
    (SELECT COUNT(*) FROM drug_alias)                    AS aliases,
    (SELECT COUNT(*) FROM trial_drug)                    AS trial_drug_links,
    (SELECT COUNT(DISTINCT nct_id) FROM trial_drug)      AS trials_with_drugs;
