-- 03_targets.sql
-- Owner: Riana
-- Tables: target, mechanism_class, drug_mechanism
-- Depends on: 02_drugs (drug.drug_id, drug.chembl_id)
-- Loads from: data/processed/chembl_targets.csv,
--             data/processed/chembl_mechanisms.csv (hand-reviewed classes)
-- Both CSVs are produced by scripts/03_targets_extract.py

USE trial_and_error;

-- ============ DDL ============
CREATE TABLE mechanism_class (
    class_id    INT AUTO_INCREMENT PRIMARY KEY,
    class_name  VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE target (
    target_id         INT AUTO_INCREMENT PRIMARY KEY,
    target_chembl_id  VARCHAR(20) NOT NULL UNIQUE,
    pref_name         VARCHAR(255),
    target_type       VARCHAR(50),
    organism          VARCHAR(100)
);

-- One row per drug + mechanism. target_id can be null because some
-- ChEMBL mechanisms have no single target.
CREATE TABLE drug_mechanism (
    drug_mechanism_id    INT AUTO_INCREMENT PRIMARY KEY,
    drug_id              INT NOT NULL,
    target_id            INT NULL,
    class_id             INT NOT NULL,
    mechanism_of_action  VARCHAR(255) NOT NULL,
    action_type          VARCHAR(50),
    FOREIGN KEY (drug_id)   REFERENCES drug(drug_id),
    FOREIGN KEY (target_id) REFERENCES target(target_id),
    FOREIGN KEY (class_id)  REFERENCES mechanism_class(class_id)
);


-- ============ LOAD ============
-- Load targets
LOAD DATA LOCAL INFILE 'data/processed/chembl_targets.csv'
INTO TABLE target
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(target_chembl_id, pref_name, target_type, organism);

-- Stage the reviewed mechanisms, then resolve ChEMBL IDs to real keys
CREATE TEMPORARY TABLE stage_mechanism (
    molecule_chembl_id   VARCHAR(20),
    mechanism_of_action  VARCHAR(255),
    action_type          VARCHAR(50),
    target_chembl_id     VARCHAR(20),
    target_name          VARCHAR(255),
    suggested_class      VARCHAR(50),
    mechanism_class      VARCHAR(50)
);

LOAD DATA LOCAL INFILE 'data/processed/chembl_mechanisms.csv'
INTO TABLE stage_mechanism
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(molecule_chembl_id, mechanism_of_action, @action_type, @target_id,
 target_name, suggested_class, @mech_class)
SET action_type      = NULLIF(@action_type, ''),
    target_chembl_id = NULLIF(@target_id, ''),
    mechanism_class  = TRIM(TRAILING '\r' FROM @mech_class);

INSERT INTO mechanism_class (class_name)
SELECT DISTINCT mechanism_class
FROM stage_mechanism
WHERE mechanism_class <> '';

-- The inner join to drug keeps only drugs that appear in our Alzheimer's
-- trials; ChEMBL drugs with no matching trial are dropped on purpose.
INSERT INTO drug_mechanism
    (drug_id, target_id, class_id, mechanism_of_action, action_type)
SELECT d.drug_id, t.target_id, mc.class_id, s.mechanism_of_action, s.action_type
FROM stage_mechanism s
JOIN drug d             ON d.chembl_id = s.molecule_chembl_id
LEFT JOIN target t      ON t.target_chembl_id = s.target_chembl_id
JOIN mechanism_class mc ON mc.class_name = s.mechanism_class;

DROP TEMPORARY TABLE stage_mechanism;

-- Flag drugs that ChEMBL classifies as diagnostic, in case name matching missed them.
-- Choline is skipped: ChEMBL lists its PET-scan use, but in these trials it's a supplement.
UPDATE drug d
JOIN drug_mechanism dm  ON dm.drug_id = d.drug_id
JOIN mechanism_class mc ON mc.class_id = dm.class_id
SET d.is_diagnostic = TRUE
WHERE mc.class_name = 'Diagnostic / imaging'
  AND d.drug_name <> 'choline';